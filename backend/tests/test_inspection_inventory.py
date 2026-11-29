import pytest
from backend.tests.test_api import post, setup_component


@pytest.mark.parametrize('scope', ['assets', 'components'])
def test_inspections_never_consume_inventory(client, scope):
    asset, component = setup_component(client)
    owner = asset if scope == 'assets' else component
    stock = post(client, '/inventory', {'name':'Spare battery'})
    post(client, f"/inventory/{stock['id']}/adjust", {'delta':3})
    route = f"/{scope}/{owner['id']}/maintenance"
    before = client.get('/api/state').json()
    rejected = client.post('/api' + route, json={'action':'inspect','inventory_id':stock['id'],'quantity':2})
    assert rejected.status_code == 422
    assert 'Inspections cannot consume inventory' in rejected.json()['detail']
    after = client.get('/api/state').json()
    assert after['inventory'] == before['inventory']
    assert after['stock_moves'] == before['stock_moves']
    assert after['maintenance'] == before['maintenance']
    assert after['asset_maintenance'] == before['asset_maintenance']
    post(client, route, {'action':'inspect','note':'Checked; no parts used'})
    after = client.get('/api/state').json()
    assert after['inventory'] == before['inventory']
    assert after['stock_moves'] == before['stock_moves']
    history = after['asset_maintenance' if scope == 'assets' else 'maintenance']
    assert len(history) == 1 and history[0]['action'] == 'inspect'
