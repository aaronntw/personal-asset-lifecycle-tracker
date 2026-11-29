from backend.tests.test_api import post, setup_component, activity, OLD
from backend.tests.test_device_care import sensor, asset_rule, state_update


def delete(client,asset,**extra):
    return client.post(f"/api/assets/{asset['id']}/maintenance",json={'action':'delete','confirm_name':asset['name'],**extra})


def test_asset_deletion_requires_confirmation_and_cannot_consume_stock(client):
    asset=post(client,'/assets',{'name':'Spare sensor'})
    stock=post(client,'/inventory',{'name':'Battery'})
    post(client,f"/inventory/{stock['id']}/adjust",{'delta':2})
    assert delete(client,asset,confirm_name='wrong').status_code==422
    assert delete(client,asset,inventory_id=stock['id']).status_code==422
    assert delete(client,asset,cost=1).status_code==422
    state=client.get('/api/state').json()
    assert len(state['assets'])==1 and state['inventory'][0]['quantity']==2
    assert delete(client,asset).status_code==200
    state=client.get('/api/state').json()
    assert not state['assets']
    assert state['inventory'][0]['quantity']==2 and len(state['stock_moves'])==1


def test_asset_deletion_removes_owned_data_but_keeps_other_asset(client):
    asset=sensor(client)
    other=post(client,'/assets',{'name':'Other asset'})
    rule=asset_rule(client,asset)
    post(client,f"/assets/{asset['id']}/maintenance",{'action':'service','rule_id':rule['id'],'occurred_at':'2021-01-01T00:00:00+00:00'})
    post(client,'/readings',{'asset_id':asset['id'],'source':'manual','external_id':'one','metric':'cycles','value':2,'mode':'delta','profile':'manual','occurred_at':'2022-01-01T00:00:00+00:00'})
    assert state_update(client,'sensor.hallway_battery','75').status_code==200
    post(client,'/notifications/evaluate',{})
    assert client.get('/api/state').json()['notifications']
    assert delete(client,asset).status_code==200
    state=client.get('/api/state').json()
    assert [a['id'] for a in state['assets']]==[other['id']]
    for key in ('asset_rules','asset_maintenance','readings','notifications'):
        assert not state[key]
    assert state_update(client,'sensor.hallway_battery','75').status_code==404
    tables=client.get('/api/export').json()['tables']
    assert not tables['device_states']


def test_garmin_records_survive_asset_deletion_as_unassigned(client):
    asset=post(client,'/assets',{'name':'Old bike'})
    other=post(client,'/assets',{'name':'Other bike'})
    post(client,'/mappings',{'asset_id':asset['id'],'activity_type':'road_cycling','profile':'outdoor'})
    post(client,'/garmin/import',[activity(1),activity(2)])
    rows=client.get('/api/state').json()['activities']
    assert client.put(f"/api/activities/{rows[0]['id']}",json={'asset_id':asset['id'],'profile':'outdoor'}).status_code==200
    assert delete(client,asset).status_code==200
    state=client.get('/api/state').json()
    assert len(state['activities'])==2 and all(a['asset_id'] is None for a in state['activities'])
    assert state['garmin_import']['unassigned']==2
    assert any(a['assigned'] for a in state['activities'])
    assert not state['mappings']
    assert state['assets'][0]['id']==other['id']
    # Reimport never references the deleted asset or erases activity history.
    post(client,'/garmin/import',[activity(1),activity(2)])
    assert all(a['asset_id'] is None for a in client.get('/api/state').json()['activities'])


def test_component_installation_history_blocks_asset_deletion_even_after_removal(client):
    asset,part=setup_component(client)
    assert delete(client,asset).status_code==409
    post(client,f"/components/{part['id']}/maintenance",{'action':'remove'})
    assert delete(client,asset).status_code==409
    state=client.get('/api/state').json()
    assert state['assets'] and state['components'] and state['installations']
    assert state['maintenance'][0]['action']=='remove'
    post(client,f"/components/{part['id']}/maintenance",{'action':'delete','confirm_name':part['name']})
    assert delete(client,asset).status_code==200


def test_failed_asset_deletion_rolls_back_mappings_readings_and_rules(client):
    asset,part=setup_component(client)
    rule=asset_rule(client,asset)
    post(client,'/mappings',{'asset_id':asset['id'],'activity_type':'road_cycling','profile':'outdoor'})
    post(client,'/garmin/import',[activity()])
    assert delete(client,asset).status_code==409
    state=client.get('/api/state').json()
    assert state['mappings'][0]['asset_id']==asset['id']
    assert state['activities'][0]['asset_id']==asset['id']
    assert state['asset_rules'][0]['id']==rule['id']
    assert len(state['assets'])==1 and len(state['components'])==1


def test_asset_delete_requires_web_auth(client):
    asset=post(client,'/assets',{'name':'Private asset'})
    client.cookies.clear()
    assert delete(client,asset).status_code==401
