from datetime import datetime, timezone, timedelta
import json
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from backend.app.database import Session
from backend.app.models import TABLES, AssetMaintenance, AssetRule
from backend.app.backup import restore
from backend.tests.test_api import post, OLD


def sensor(client, **extra):
    return post(client,'/assets',{'name':'M4 – Hallway','template':'smart_sensor','location':'Hallway',
        'model':'M4','battery_type':'CR2450','tracked_metrics':[],
        'ha_battery_entity':'sensor.hallway_battery','ha_availability_entity':'binary_sensor.hallway_available',**extra})


def asset_rule(client,asset,**extra):
    return post(client,'/asset-rules',{'asset_id':asset['id'],'name':'Battery check','metric':'days',
        'action':'service','threshold':365,**extra})


def state_update(client,entity,state,at=None):
    return client.post('/api/ha/states',headers={'Authorization':'Bearer test-only-ingest-token'},
        json={'entity_id':entity,'state':state,'occurred_at':at or (datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()})


def test_standalone_device_care_resets_selected_interval_and_retains_device_age(client):
    device=sensor(client)
    first=asset_rule(client,device)
    second=asset_rule(client,device,name='Annual inspection',threshold=180)
    state=client.get('/api/state').json()
    assert not state['components']
    assert state['assets'][0]['location']=='Hallway'
    assert all(r['scope']=='asset' and r['state']=='overdue' for r in state['statuses'])
    post(client,f"/assets/{device['id']}/maintenance",{'action':'service','rule_id':first['id'],'note':'Battery checked'})
    state=client.get('/api/state').json()
    assert state['statuses'][0]['value'] < .01
    assert state['statuses'][1]['state']=='overdue'
    assert state['assets'][0]['in_use_since']==OLD
    assert state['asset_maintenance'][0]['note']=='Battery checked'
    assert not state['components']


def test_asset_replacement_logs_and_consumes_stock_without_replacing_device(client):
    device=sensor(client)
    rule=asset_rule(client,device,action='replace',name='Battery replacement')
    stock=post(client,'/inventory',{'name':'CR2450'})
    post(client,f"/inventory/{stock['id']}/adjust",{'delta':2})
    post(client,f"/assets/{device['id']}/maintenance",{'action':'replace','rule_id':rule['id'],'inventory_id':stock['id'],'cost':8})
    state=client.get('/api/state').json()
    assert len(state['assets'])==1 and state['assets'][0]['id']==device['id']
    assert state['assets'][0]['in_use_since']==OLD
    assert state['inventory'][0]['quantity']==1
    assert state['statuses'][0]['value'] < .01
    assert state['asset_maintenance'][0]['cost']==8
    assert not state['components']


def test_asset_maintenance_ownership_stock_failure_and_disabled_rule(client):
    device=sensor(client)
    other=post(client,'/assets',{'name':'Other'})
    rule=asset_rule(client,device)
    assert client.post(f"/api/assets/{other['id']}/maintenance",json={'action':'service','rule_id':rule['id']}).status_code==422
    assert client.post(f"/api/assets/{device['id']}/maintenance",json={'action':'service'}).status_code==422
    stock=post(client,'/inventory',{'name':'Battery'})
    assert client.post(f"/api/assets/{device['id']}/maintenance",json={'action':'service','rule_id':rule['id'],'inventory_id':stock['id']}).status_code==409
    assert not client.get('/api/state').json()['asset_maintenance']
    assert client.put(f"/api/asset-rules/{rule['id']}",json={**{k:v for k,v in rule.items() if k!='id'},'enabled':False}).status_code==200
    assert client.get('/api/state').json()['statuses'][0]['state']=='inactive'


def test_battery_and_availability_states_replay_stale_and_unknown(client):
    device=sensor(client)
    asset_rule(client,device,metric='condition',direction='lte',threshold=20)
    now=datetime.now(timezone.utc)-timedelta(minutes=1)
    at=now.isoformat()
    assert state_update(client,'sensor.hallway_battery','15',at).status_code==200
    assert state_update(client,'sensor.hallway_battery','15',at).status_code==200
    assert state_update(client,'sensor.hallway_battery','16',at).status_code==409
    assert state_update(client,'sensor.hallway_battery','90',(now-timedelta(seconds=1)).isoformat()).status_code==409
    assert state_update(client,'binary_sensor.hallway_available','on',at).status_code==200
    state=client.get('/api/state').json()
    assert state['assets'][0]['device']['battery']['value']==15
    assert state['assets'][0]['device']['availability']['state']=='available'
    assert state['statuses'][0]['state']=='overdue'
    assert len(state['notifications'])==1
    assert state['notifications'][0]['payload']['asset_id']==device['id']
    later=(now+timedelta(seconds=1)).isoformat()
    assert state_update(client,'sensor.hallway_battery','unknown',later).status_code==200
    assert state_update(client,'binary_sensor.hallway_available','off',later).status_code==200
    state=client.get('/api/state').json()
    assert state['statuses'][0]['state']=='unknown'
    assert state['assets'][0]['device']['last_seen']==at
    assert state['assets'][0]['device']['availability']['state']=='unavailable'


@pytest.mark.parametrize('value',['-1','101','nan','inf','bad'])
def test_invalid_battery_state_rejected(client,value):
    sensor(client)
    assert state_update(client,'sensor.hallway_battery',value).status_code==422


def test_entity_scope_auth_reference_change_and_stale_status(client):
    device=sensor(client)
    rule=asset_rule(client,device,metric='condition',direction='lte',threshold=20)
    assert client.post('/api/ha/states',json={'entity_id':'sensor.hallway_battery','state':'10','occurred_at':OLD}).status_code==401
    assert state_update(client,'sensor.unknown','10').status_code==404
    assert state_update(client,'sensor.hallway_battery','10',OLD).status_code==200
    assert client.get('/api/state').json()['statuses'][0]['state']=='unknown'
    updated={k:v for k,v in device.items() if k not in ('id','created_at')}
    updated['ha_battery_entity']='sensor.new_battery'
    assert client.put(f"/api/assets/{device['id']}",json=updated).status_code==200
    assert state_update(client,'sensor.hallway_battery','20').status_code==404
    assert client.get('/api/state').json()['assets'][0]['device']['battery'] is None
    assert state_update(client,'sensor.new_battery','95').status_code==200
    assert client.get('/api/state').json()['statuses'][0]['state']=='healthy'


def test_upgrade_and_backup_preserve_components_and_new_asset_history(client,tmp_path):
    device=sensor(client)
    post(client,'/components',{'name':'Battery','asset_id':device['id'],'in_use_since':OLD})
    rule=asset_rule(client,device)
    post(client,f"/assets/{device['id']}/maintenance",{'rule_id':rule['id'],'action':'service'})
    state_update(client,'sensor.hallway_battery','88')
    backup=client.get('/api/export').json()
    path=tmp_path/'new.json';path.write_text(json.dumps(backup),encoding='utf-8')
    with Session.begin() as db:
        for model in reversed(TABLES):db.query(model).delete()
    restore(path)
    state=client.get('/api/state').json()
    assert len(state['components'])==1 and len(state['asset_maintenance'])==1
    assert state['assets'][0]['device']['battery']['value']==88
    # An older backup need not contain the new tables or device metadata.
    for key in ('asset_rules','asset_maintenance','device_states'):backup['tables'].pop(key)
    for key in ('template','location','model','battery_type','ha_battery_entity','ha_availability_entity'):
        backup['tables']['assets'][0].pop(key)
    path.write_text(json.dumps(backup),encoding='utf-8')
    with Session.begin() as db:
        for model in reversed(TABLES):db.query(model).delete()
    restore(path)
    state=client.get('/api/state').json()
    assert state['assets'][0]['template']=='custom'
    assert len(state['installations'])==1
    assert not state['asset_maintenance']
