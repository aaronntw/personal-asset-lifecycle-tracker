import pytest
from backend.tests.test_api import post, setup_component

AT = '2022-01-01T00:00:00+00:00'
LATER = '2022-02-01T00:00:00+00:00'


@pytest.mark.parametrize('scope', ['assets', 'components'])
def test_edit_existing_entry_in_place(client, scope):
    asset, component = setup_component(client)
    owner = asset if scope == 'assets' else component
    path = f"/{scope}/{owner['id']}/maintenance"
    event = post(client, path, {'action':'inspect', 'occurred_at':AT})
    edits = {'title':'Check cleats', 'cost':12.5, 'note':'Bolts secure', 'occurred_at':LATER}
    url = f"/api{path}/{event['id']}"
    assert client.put(url, json={**edits,'action':'replace'}).status_code == 422
    result = client.put(url, json=edits).json()
    assert (result['id'], result['title'], result['cost'], result['note'], result['created_at']) == (
        event['id'], 'Check cleats', 12.5, 'Bolts secure', LATER)
    assert client.put(url, json={**edits,'title':' '}).status_code == 422


def test_replacement_metadata_edit_keeps_installations_and_stock(client):
    asset, component = setup_component(client)
    path = f"/components/{component['id']}/maintenance"
    event = post(client, path, {'action':'replace','title':'Install chain','occurred_at':AT})
    url = f"/api{path}/{event['id']}"
    edits = {'title':'Replace chain','note':'New chain fitted','cost':80}
    assert client.put(url,json={**edits,'occurred_at':LATER}).status_code == 409
    before = client.get('/api/state').json()
    assert client.put(url,json=edits).is_success
    after = client.get('/api/state').json()
    assert before['installations'] == after['installations']
    assert len(after['maintenance']) == 1


def test_service_date_correction_recalculates_baseline(client):
    asset, component = setup_component(client)
    path = f"/components/{component['id']}/maintenance"
    rule = post(client, '/rules', {'component_id':component['id'],'name':'Lube','metric':'km','action':'service','threshold':200})
    event = post(client, path, {'action':'service','rule_id':rule['id'],'occurred_at':AT,'title':'Lubricate chain'})
    from backend.tests.test_api import reading
    assert reading(client,asset['id'],50,'2022-01-15T00:00:00Z','ride').is_success
    assert client.get('/api/state').json()['statuses'][0]['value'] == 50
    assert client.put(f"/api{path}/{event['id']}",json={
        'title':'Lube chain','note':'','cost':0,'occurred_at':LATER}).is_success
    assert client.get('/api/state').json()['statuses'][0]['value'] == 0
