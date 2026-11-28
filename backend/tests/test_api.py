import json
from datetime import datetime, timezone, timedelta
import httpx
import pytest
from sqlalchemy import select
from backend.app.database import Session
from backend.app.models import Notification, Rule, Asset, Component, Activity
from backend.app.garmin import GarminClient, TOKEN_PATH, ACTIVITIES_PATH
from backend.app.notifications import evaluate, deliver
from backend.app.backup import restore
from backend.tests.garmin_fixtures import TOKEN

OLD = '2020-01-01T00:00:00+00:00'


def post(c, path, data):
    if path == '/assets':
        data = {'in_use_since': OLD, **data}
    r = c.post('/api' + path, json=data)
    assert r.status_code == 200, r.text
    return r.json()


def setup_component(c, profiles=None):
    a = post(c, '/assets', {'name':'Road bike', 'offsets':{'km':100}})
    part = post(c, '/components', {'name':'Chain','created_at':OLD,'profiles':profiles or ['indoor','outdoor','manual']})
    post(c, f"/components/{part['id']}/install", {'asset_id':a['id'],'started_at':OLD})
    return a, part


def reading(c, asset, value, at, key, **extra):
    return c.post('/api/readings', json={'asset_id':asset,'source':'manual','external_id':key,'metric':'km','mode':'delta','profile':'outdoor','value':value,'occurred_at':at,**extra})


def test_auth_csrf_and_ingest_scope(client):
    client.cookies.clear()
    assert client.get('/api/state').status_code == 401
    assert client.post('/api/assets', json={'name':'x'}).status_code == 401
    assert client.post('/api/auth/login', headers={'Origin':'https://evil.test'}, json={'username':'admin','password':'test-only-password'}).status_code == 403
    assert client.post('/api/auth/login', json={'username':'admin','password':'wrong'}).status_code == 401
    post(client,'/auth/login',{'username':'admin','password':'test-only-password'})
    client.headers.pop('X-Requested-With')
    assert client.post('/api/assets',json={'name':'x'}).status_code == 403
    assert client.get('/api/state',headers={'Authorization':'Bearer test-only-ingest-token'}).status_code == 200
    client.cookies.clear()
    assert client.get('/api/state',headers={'Authorization':'Bearer test-only-ingest-token'}).status_code == 401


def test_component_transfer_profiles_and_shared_odometer(client):
    a,part=setup_component(client,['outdoor'])
    b=post(client,'/assets',{'name':'Other bike'})
    assert reading(client,a['id'],10,'2021-01-01T00:00:00+00:00','a').status_code==200
    assert reading(client,a['id'],50,'2021-02-01T00:00:00+00:00','b',profile='indoor').status_code==200
    post(client,f"/components/{part['id']}/install",{'asset_id':b['id'],'started_at':'2022-01-01T00:00:00+00:00'})
    assert reading(client,a['id'],20,'2023-01-01T00:00:00+00:00','c').status_code==200
    assert reading(client,b['id'],5,'2023-01-01T00:00:00+00:00','d').status_code==200
    state=client.get('/api/state').json()
    assert state['assets'][0]['metrics']['km']==180
    assert state['components'][0]['metrics']['km']==15
    assert len([i for i in state['installations'] if not i['ended_at']])==1


def test_service_resets_only_selected_rule_and_replacement_consumes_stock(client):
    a,c=setup_component(client)
    rule=post(client,'/rules',{'component_id':c['id'],'name':'Lube','action':'service','metric':'km','threshold':100})
    replacement=post(client,'/rules',{'component_id':c['id'],'name':'Replace chain','action':'replace','metric':'km','threshold':200})
    assert reading(client,a['id'],120,'2021-01-01T00:00:00+00:00','a').status_code==200
    item=post(client,'/inventory',{'name':'Spare chain'})
    post(client,f"/inventory/{item['id']}/adjust",{'delta':2,'cost':200,'note':'Purchase'})
    post(client,f"/components/{c['id']}/maintenance",{'action':'service','rule_id':rule['id']})
    statuses=client.get('/api/state').json()['statuses']
    assert statuses[0]['value']==0
    assert statuses[1]['value']==120
    result=post(client,f"/components/{c['id']}/maintenance",{'action':'replace','rule_id':replacement['id'],'inventory_id':item['id']})
    state=client.get('/api/state').json()
    assert state['components'][0]['retired']
    assert state['inventory'][0]['quantity']==1
    assert len(state['rules'])==4
    assert result['replacement_id']!=c['id']
    assert all(r['value']==0 for r in state['statuses'] if r['component_id']==result['replacement_id'])
    assert client.post(f"/api/components/{c['id']}/maintenance",json={'action':'replace','inventory_id':item['id']}).status_code==409
    assert client.get('/api/state').json()['inventory'][0]['quantity']==1


def test_insufficient_stock_rolls_back_replacement(client):
    _,c=setup_component(client)
    item=post(client,'/inventory',{'name':'Spare'})
    assert client.post(f"/api/components/{c['id']}/maintenance",json={'action':'replace','inventory_id':item['id']}).status_code==409
    assert not client.get('/api/state').json()['components'][0]['retired']


def test_counter_replay_stale_reset_and_future_rejected(client):
    a,_=setup_component(client)
    assert reading(client,a['id'],1000,'2021-01-01T00:00:00+00:00','1',mode='counter').status_code==200
    assert reading(client,a['id'],1010,'2021-01-02T00:00:00+00:00','2',mode='counter').status_code==200
    assert reading(client,a['id'],1010,'2021-01-02T00:00:00+00:00','2',mode='counter').status_code==200
    assert reading(client,a['id'],1011,'2021-01-02T00:00:00+00:00','2',mode='counter').status_code==409
    assert reading(client,a['id'],9,'2021-01-03T00:00:00+00:00','3',mode='counter').status_code==409
    assert reading(client,a['id'],1012,'2020-01-03T00:00:00+00:00','4',mode='counter').status_code==409
    future=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    assert reading(client,a['id'],1012,future,'5',mode='counter').status_code==422
    assert client.get('/api/state').json()['assets'][0]['metrics']['km']==110


def activity(id=1,distance=10000):
    return {'activityId':id,'activityName':'Ride','activityType':{'typeKey':'road_cycling'},'startTimeGMT':'2021-01-01 00:00:00','distance':distance,'movingDuration':3600}


def test_garmin_reimport_correction_assignment_and_indoor(client):
    a,c=setup_component(client,['outdoor'])
    post(client,'/mappings',{'activity_type':'road_cycling','profile':'outdoor','asset_id':a['id']})
    post(client,'/garmin/import',[activity()])
    post(client,'/garmin/import',[activity(distance=20000)])
    state=client.get('/api/state').json()
    assert len(state['activities'])==1
    assert state['assets'][0]['metrics']['km']==120
    assert state['components'][0]['metrics']['km']==20
    id=state['activities'][0]['id']
    assert client.put(f'/api/activities/{id}',json={'asset_id':a['id'],'profile':'indoor','ignored':False}).status_code==200
    post(client,'/garmin/import',[activity(distance=30000)])
    assert client.get('/api/state').json()['components'][0]['metrics'].get('km',0)==0
    client.put(f'/api/activities/{id}',json={'asset_id':None,'profile':'indoor','ignored':True})
    assert client.get('/api/state').json()['assets'][0]['metrics']['km']==100


def test_no_sensor_activity_double_count(client):
    a,_=setup_component(client)
    assert reading(client,a['id'],10,'2021-01-01T00:00:00+00:00','1').status_code==200
    post(client,'/mappings',{'activity_type':'road_cycling','profile':'outdoor','asset_id':a['id']})
    assert client.post('/api/garmin/import',json=[activity()]).status_code==422
    assert not client.get('/api/state').json()['activities']


def test_garmin_official_host_pagination_token_cache_and_401(monkeypatch):
    monkeypatch.setenv('GARMIN_API_KEY','fixture-only')
    calls=[]
    def handler(request):
        calls.append(request)
        assert request.url.host=='personal.connectapi.garmin.com'
        if request.url.path==TOKEN_PATH:
            assert request.headers['Authorization']=='ApiKey fixture-only'
            return httpx.Response(200,text=TOKEN,headers={'Content-Type':'text/plain'})
        assert request.url.path==ACTIVITIES_PATH
        if len(calls)==2:
            return httpx.Response(401)
        assert request.headers['Authorization']=='Bearer ' + TOKEN
        start=int(request.url.params['start'])
        return httpx.Response(200,json=[activity(i) for i in range(99)] if start==0 else [])
    gc=GarminClient(httpx.MockTransport(handler))
    assert len(gc.fetch('2021-01-01','2021-01-02'))==99
    assert len([c for c in calls if c.url.path==TOKEN_PATH])==2
    assert calls[-1].url.params['start']=='99'


def test_rule_notifications_dedupe_and_retry(client,monkeypatch):
    a,c=setup_component(client)
    post(client,'/rules',{'component_id':c['id'],'name':'Lube','action':'service','metric':'km','threshold':10})
    assert reading(client,a['id'],10,'2021-01-01T00:00:00+00:00','1').status_code==200
    post(client,'/notifications/evaluate',{})
    post(client,'/notifications/evaluate',{})
    monkeypatch.setenv('HA_NOTIFICATION_WEBHOOK_URL','https://ha.example/api/webhook/test-only')
    with Session() as db:
        assert len(list(db.scalars(select(Notification))))==1
        deliver(db,httpx.MockTransport(lambda r:httpx.Response(503)))
        item=db.scalar(select(Notification))
        assert item.status=='pending' and item.attempts==1
        item.next_at=OLD
        db.commit()
        deliver(db,httpx.MockTransport(lambda r:httpx.Response(200)))
        assert item.status=='accepted'
        deliver(db,httpx.MockTransport(lambda r:pytest.fail('Successful event must not repeat')))


def test_export_restore_roundtrip(client,tmp_path):
    setup_component(client)
    snapshot=client.get('/api/export').json()
    path=tmp_path/'backup.json'
    path.write_text(json.dumps(snapshot),encoding='utf-8')
    with pytest.raises(ValueError,match='empty'):
        restore(path)
    from backend.app.models import TABLES
    with Session.begin() as db:
        for model in reversed(TABLES):
            db.query(model).delete()
    restore(path)
    result=client.get('/api/export').json()
    assert result['tables']==snapshot['tables']


def test_validation_and_login_rate_limit(client):
    assert client.post('/api/assets',json={'name':'x','offsets':{'km':-1}}).status_code==422
    assert client.post('/api/components',json={'name':'x','created_at':'2020-01-01'}).status_code==422
    for _ in range(10):
        assert client.post('/api/auth/login',json={'username':'admin','password':'bad'}).status_code==401
    assert client.post('/api/auth/login',json={'username':'admin','password':'bad'}).status_code==429


def test_schema_matches_verified_official_activity_contract():
    contract=json.load(open('docs/garmin-contract.json',encoding='utf-8'))
    assert ACTIVITIES_PATH in contract['paths']
    properties=contract['components']['schemas']['SummarizedActivityDTO']['properties']
    assert 'meters' in properties['distance']['description']
    assert 'seconds' in properties['movingDuration']['description']


def test_complete_window_reconciles_deletions_without_erasing_audit(client):
    from backend.app.garmin import reconcile
    a,_=setup_component(client)
    post(client,'/mappings',{'activity_type':'road_cycling','profile':'outdoor','asset_id':a['id']})
    incoming={**activity(), 'startTimeLocal':'2021-01-01 08:00:00'}
    with Session() as db:
        reconcile(db,[incoming],'2021-01-01','2021-01-02')
        db.commit()
        reconcile(db,[],'2021-01-01','2021-01-02')
        db.commit()
        assert db.scalar(select(Activity)).missing
    state=client.get('/api/state').json()
    assert len(state['activities'])==1
    assert state['assets'][0]['metrics']['km']==100
    with Session() as db:
        reconcile(db,[incoming],'2021-01-01','2021-01-02')
        db.commit()
    assert client.get('/api/state').json()['assets'][0]['metrics']['km']==110


def test_calendar_rule_and_stale_condition(client):
    _,c=setup_component(client)
    post(client,'/rules',{'component_id':c['id'],'name':'Annual service','action':'service','metric':'days','threshold':365})
    post(client,'/rules',{'component_id':c['id'],'name':'Battery','action':'replace','metric':'condition','threshold':20,'direction':'lte'})
    state=client.get('/api/state').json()
    assert state['statuses'][0]['state']=='overdue'
    assert state['statuses'][1]['state']=='unknown'


def test_ingest_dedicated_token_and_parent_install_order(client):
    a,parent=setup_component(client)
    child=post(client,'/components',{'name':'Child part','parent_id':parent['id'],'created_at':OLD})
    post(client,f"/components/{child['id']}/install",{'asset_id':a['id'],'started_at':OLD})
    b=post(client,'/assets',{'name':'Another bike'})
    assert client.post(f"/api/components/{parent['id']}/install",json={'asset_id':b['id']}).status_code==409
    client.cookies.clear()
    body={'asset_id':a['id'],'source':'ha','external_id':'1','metric':'km','mode':'counter','profile':'outdoor','value':100,'occurred_at':OLD}
    assert client.post('/api/metrics/ingest',json=body).status_code==401
    assert client.post('/api/metrics/ingest',json=body,headers={'Authorization':'Bearer test-only-ingest-token'}).status_code==200


def test_migration_schema_matches_application_models(client):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from backend.app.database import engine, Base
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata)==[]


def test_component_edit_detach_and_cycle_prevention(client):
    a,parent=setup_component(client)
    child=post(client,'/components',{'name':'Child','parent_id':parent['id'],'created_at':OLD})
    body={'name':parent['name'],'parent_id':child['id'],'created_at':OLD}
    assert client.put(f"/api/components/{parent['id']}",json=body).status_code==422
    assert client.put(f"/api/components/{child['id']}",json={'name':'Child','parent_id':None,'created_at':OLD}).status_code==200
    post(client,f"/components/{parent['id']}/maintenance",{'action':'replace'})
