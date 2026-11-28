from backend.tests.test_api import post, setup_component, reading, OLD


def test_removal_keeps_history_and_usage(client):
    asset, part = setup_component(client)
    reading(client, asset['id'], 12, '2021-01-01T00:00:00+00:00', 'a')
    post(client, f"/components/{part['id']}/maintenance", {'action':'remove','note':'Stored spare'})
    state = client.get('/api/state').json()
    assert not state['components'][0]['retired']
    assert state['components'][0]['metrics']['km'] == 12
    assert state['installations'][0]['ended_at']
    assert state['maintenance'][0]['action'] == 'remove'
    assert state['maintenance'][0]['note'] == 'Stored spare'


def test_delete_confirmation_and_related_records(client):
    asset, part = setup_component(client)
    reading(client, asset['id'], 120, '2021-01-01T00:00:00+00:00', 'a')
    post(client, '/rules', {'component_id':part['id'],'name':'Service','action':'service','metric':'km','threshold':100})
    post(client, f"/components/{part['id']}/maintenance", {'action':'inspect'})
    post(client, '/notifications/evaluate', {})
    route = f"/api/components/{part['id']}/maintenance"
    assert client.post(route, json={'action':'delete','confirm_name':'wrong'}).status_code == 422
    assert client.get('/api/state').json()['components']
    assert client.post(route, json={'action':'delete','confirm_name':part['name']}).status_code == 200
    state = client.get('/api/state').json()
    for table in ('components','rules','installations','maintenance','notifications'):
        assert not state[table]
    assert state['assets'][0]['metrics']['km'] == 220
    assert state['readings']


def test_parent_removal_and_deletion_are_atomic(client):
    asset, parent = setup_component(client)
    child = post(client, '/components', {'name':'Child','parent_id':parent['id'],'asset_id':asset['id'],'in_use_since':OLD})
    route = f"/api/components/{parent['id']}/maintenance"
    assert client.post(route, json={'action':'remove'}).status_code == 409
    assert client.post(route, json={'action':'delete','confirm_name':parent['name']}).status_code == 409
    state = client.get('/api/state').json()
    assert not state['maintenance']
    assert all(not i['ended_at'] for i in state['installations'])
    post(client, f"/components/{child['id']}/maintenance", {'action':'delete','confirm_name':'Child'})
    post(client, f"/components/{parent['id']}/maintenance", {'action':'delete','confirm_name':parent['name']})
    assert not client.get('/api/state').json()['components']


def test_type_survives_edit_replacement_and_retired_deletion(client):
    asset, part = setup_component(client)
    edit = client.put(f"/api/components/{part['id']}", json={'name':part['name'],'component_type':'Drivetrain','created_at':OLD})
    assert edit.status_code == 200
    replacement = post(client, f"/components/{part['id']}/maintenance", {'action':'replace'})
    assert all(c['component_type'] == 'Drivetrain' for c in client.get('/api/state').json()['components'])
    post(client, f"/components/{part['id']}/maintenance", {'action':'delete','confirm_name':part['name']})
    assert client.get('/api/state').json()['components'][0]['id'] == replacement['replacement_id']


def test_delete_does_not_consume_inventory(client):
    _, part = setup_component(client)
    item = post(client, '/inventory', {'name':'Spare'})
    post(client, f"/inventory/{item['id']}/adjust", {'delta':2})
    route = f"/api/components/{part['id']}/maintenance"
    assert client.post(route, json={'action':'delete','confirm_name':part['name'],'inventory_id':item['id']}).status_code == 422
    post(client, route.removeprefix('/api'), {'action':'delete','confirm_name':part['name']})
    state = client.get('/api/state').json()
    assert state['inventory'][0]['quantity'] == 2
    assert len(state['stock_moves']) == 1
