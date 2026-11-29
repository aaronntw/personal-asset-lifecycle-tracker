from datetime import datetime, timezone, timedelta
from backend.tests.test_api import post, setup_component, reading, OLD

AT = '2022-01-01T00:00:00+00:00'


def test_backdated_replacement_splits_usage_and_dates_inventory(client):
    asset,part=setup_component(client)
    rule=post(client,'/rules',{'component_id':part['id'],'name':'Replace','action':'replace','metric':'km','threshold':100})
    for index,(at,value) in enumerate([('2021-01-01T00:00:00+00:00',10),(AT,20),('2023-01-01T00:00:00+00:00',30)]):
        assert reading(client,asset['id'],value,at,str(index)).status_code==200
    stock=post(client,'/inventory',{'name':'Spare'})
    post(client,f"/inventory/{stock['id']}/adjust",{'delta':2})
    event=post(client,f"/components/{part['id']}/maintenance",{'action':'replace','rule_id':rule['id'],
        'occurred_at':'2022-01-01T08:00:00+08:00','inventory_id':stock['id'],'replacement_name':'New chain'})
    assert event['created_at']==AT
    state=client.get('/api/state').json()
    old,new=state['components']
    assert old['retired'] and old['metrics']['km']==10
    assert old['metrics']['days']==731
    assert new['created_at']==AT and new['in_use_since']==AT
    assert new['metrics']['km']==50
    assert state['assets'][0]['metrics']['km']==160
    assert state['installations'][0]['ended_at']==AT
    assert state['installations'][1]['started_at']==AT
    assert state['inventory'][0]['quantity']==1
    assert state['stock_moves'][-1]['created_at']==AT
    assert state['statuses'][-1]['value']==50


def test_backdated_replacement_recalculates_late_imports(client):
    from backend.tests.test_api import activity
    asset,part=setup_component(client)
    post(client,'/mappings',{'asset_id':asset['id'],'activity_type':'road_cycling','profile':'outdoor'})
    post(client,f"/components/{part['id']}/maintenance",{'action':'replace','occurred_at':AT})
    post(client,'/garmin/import',[activity(1),dict(activity(2),startTimeGMT='2023-01-01 00:00:00',distance=30000)])
    state=client.get('/api/state').json()
    assert state['components'][0]['metrics']['km']==10
    assert state['components'][1]['metrics']['km']==30


def test_backdated_service_uses_event_order_not_entry_order(client):
    asset,part=setup_component(client)
    rule=post(client,'/rules',{'component_id':part['id'],'name':'Service','action':'service','metric':'km','threshold':100})
    for index,(at,value) in enumerate([('2021-01-01T00:00:00+00:00',10),('2023-01-01T00:00:00+00:00',30)]):
        assert reading(client,asset['id'],value,at,str(index)).status_code==200
    post(client,f"/components/{part['id']}/maintenance",{'action':'service','rule_id':rule['id'],'occurred_at':AT})
    post(client,f"/components/{part['id']}/maintenance",{'action':'service','rule_id':rule['id'],'occurred_at':'2020-12-01T00:00:00+00:00'})
    assert client.get('/api/state').json()['statuses'][0]['value']==30


def test_invalid_replacement_dates_leave_stock_and_history_intact(client):
    asset,part=setup_component(client)
    stock=post(client,'/inventory',{'name':'Spare'})
    post(client,f"/inventory/{stock['id']}/adjust",{'delta':2})
    future=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    route=f"/api/components/{part['id']}/maintenance"
    for at in ('2019-01-01T00:00:00+00:00',future,'2022-01-01T00:00:00','not-a-date'):
        assert client.post(route,json={'action':'replace','occurred_at':at,'inventory_id':stock['id']}).status_code==422
    state=client.get('/api/state').json()
    assert len(state['components'])==1 and not state['components'][0]['retired']
    assert not state['maintenance']
    assert not state['installations'][0]['ended_at']
    assert state['inventory'][0]['quantity']==2


def test_backdating_before_transfer_or_later_care_is_rejected(client):
    asset,part=setup_component(client)
    other=post(client,'/assets',{'name':'Other'})
    post(client,f"/components/{part['id']}/install",{'asset_id':other['id'],'started_at':'2023-01-01T00:00:00+00:00'})
    route=f"/api/components/{part['id']}/maintenance"
    assert client.post(route,json={'action':'replace','occurred_at':AT}).status_code==409
    post(client,f"/components/{part['id']}/maintenance",{'action':'inspect','occurred_at':'2024-01-01T00:00:00+00:00'})
    assert client.post(route,json={'action':'replace','occurred_at':'2023-06-01T00:00:00+00:00'}).status_code==409
    assert len(client.get('/api/state').json()['components'])==1


def test_backdated_removal_and_uninstalled_replacement(client):
    asset,part=setup_component(client)
    post(client,f"/components/{part['id']}/maintenance",{'action':'remove','occurred_at':AT})
    assert client.get('/api/state').json()['installations'][0]['ended_at']==AT
    route=f"/api/components/{part['id']}/maintenance"
    assert client.post(route,json={'action':'replace','occurred_at':'2021-01-01T00:00:00+00:00'}).status_code==409
    post(client,f"/components/{part['id']}/maintenance",{'action':'replace','occurred_at':'2023-01-01T00:00:00+00:00'})
    state=client.get('/api/state').json()
    assert len(state['installations'])==1
    assert state['components'][1]['created_at']=='2023-01-01T00:00:00+00:00'


def test_backdated_asset_replacement_preserves_device_and_resets_from_chosen_date(client):
    asset=post(client,'/assets',{'name':'Sensor','template':'smart_sensor','tracked_metrics':[]})
    rule=post(client,'/asset-rules',{'asset_id':asset['id'],'name':'Battery','action':'replace','metric':'days','threshold':365})
    event=post(client,f"/assets/{asset['id']}/maintenance",{'action':'replace','rule_id':rule['id'],'occurred_at':AT})
    post(client,f"/assets/{asset['id']}/maintenance",{'action':'replace','rule_id':rule['id'],'occurred_at':'2021-01-01T00:00:00+00:00'})
    state=client.get('/api/state').json()
    expected=(datetime.now(timezone.utc)-datetime.fromisoformat(AT)).total_seconds()/86400
    assert abs(state['statuses'][0]['value']-expected)<.01
    assert event['created_at']==AT
    assert state['assets'][0]['in_use_since']==OLD
    assert len(state['assets'])==1 and not state['components']


def test_default_date_remains_now_for_legacy_clients(client):
    _,part=setup_component(client)
    before=datetime.now(timezone.utc)
    event=post(client,f"/components/{part['id']}/maintenance",{'action':'replace'})
    assert before <= datetime.fromisoformat(event['created_at']) <= datetime.now(timezone.utc)
