from backend.tests.test_form_updates import asset, OLD


def create(client, asset_id=None, at=OLD, **extra):
    result = client.post('/api/components', json={'name':'Chain', 'asset_id':asset_id,
                         'in_use_since':at, **extra})
    assert result.status_code == 200, result.text
    return result.json()


def edit(client, id, at, **extra):
    return client.put(f'/api/components/{id}', json={'name':'Chain', 'in_use_since':at, **extra})


def add_usage(client, asset_id, at, value):
    result = client.post('/api/readings', json={'asset_id':asset_id,'source':'manual',
        'external_id':at, 'metric':'km', 'mode':'delta', 'profile':'outdoor',
        'occurred_at':at, 'value':value})
    assert result.status_code == 200, result.text


def test_single_date_sets_component_and_installation(client):
    a = asset(client)
    c = create(client, a['id'])
    state = client.get('/api/state').json()
    assert state['components'][0]['in_use_since'] == OLD
    assert state['installations'][0]['started_at'] == OLD
    assert c['created_at'] == OLD


def test_date_edit_updates_installation_and_recalculates_usage(client):
    a = asset(client)
    c = create(client, a['id'])
    add_usage(client,a['id'],'2021-02-01T00:00:00+00:00',10)
    add_usage(client,a['id'],'2021-04-01T00:00:00+00:00',20)
    at = '2021-03-01T00:00:00+00:00'
    assert edit(client,c['id'],at).status_code == 200
    state = client.get('/api/state').json()
    assert state['components'][0]['in_use_since'] == at
    assert state['components'][0]['created_at'] == at
    assert state['components'][0]['metrics']['km'] == 20
    assert state['installations'][0]['started_at'] == at
    assert len(state['installations']) == 1


def test_transfer_date_and_later_edits_preserve_closed_history(client):
    a, b = asset(client), asset(client,name='Second bike')
    c = create(client,a['id'])
    add_usage(client,a['id'],'2021-01-01T00:00:00+00:00',10)
    transfer = '2022-01-01T00:00:00+00:00'
    assert edit(client,c['id'],transfer,asset_id=b['id']).status_code == 200
    first = client.get('/api/state').json()['installations'][0]
    assert first['ended_at'] == transfer
    at = '2022-02-01T00:00:00+00:00'
    assert edit(client,c['id'],at,asset_id=b['id']).status_code == 200
    add_usage(client,b['id'],'2023-01-01T00:00:00+00:00',5)
    state = client.get('/api/state').json()
    assert state['installations'][0] == first
    assert state['components'][0]['created_at'] == OLD
    assert state['components'][0]['in_use_since'] == at
    assert state['components'][0]['metrics']['km'] == 15
    assert edit(client,c['id'],'2021-01-01T00:00:00+00:00',asset_id=b['id']).status_code == 409
    assert client.get('/api/state').json()['installations'] == state['installations']


def test_legacy_installation_date_is_shown_without_changing_history(client):
    a = asset(client)
    c = client.post('/api/components',json={'name':'Chain','created_at':OLD}).json()
    at = '2021-01-01T00:00:00.123456+00:00'
    assert client.post(f"/api/components/{c['id']}/install",json={'asset_id':a['id'],'started_at':at}).status_code == 200
    assert edit(client,c['id'],at,asset_id=a['id']).status_code == 200
    state = client.get('/api/state').json()
    assert state['components'][0]['in_use_since'] == at
    assert state['components'][0]['created_at'] == OLD
    assert state['installations'][0]['started_at'] == at


def test_unassigned_part_keeps_one_editable_date(client):
    c = create(client)
    at = '2021-01-01T00:00:00+00:00'
    assert edit(client,c['id'],at,asset_id=None).status_code == 200
    state = client.get('/api/state').json()
    assert state['components'][0]['in_use_since'] == at
    assert state['installations'] == []


def test_date_correction_respects_parent_and_child_installations(client):
    a = asset(client)
    parent = create(client,a['id'],at='2021-01-01T00:00:00+00:00')
    child = create(client,a['id'],at='2022-01-01T00:00:00+00:00',parent_id=parent['id'])
    assert edit(client,child['id'],OLD,parent_id=parent['id']).status_code == 409
    assert edit(client,parent['id'],'2023-01-01T00:00:00+00:00').status_code == 409
