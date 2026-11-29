import json
from backend.tests.test_api import post, OLD
from backend.app.database import Session
from backend.app.models import TABLES
from backend.app.backup import restore


def test_household_defaults_and_garmin_sync_disabled(client):
    asset = post(client, '/assets', {'name':'Coffee machine','category':'Kitchen'})
    assert not asset['garmin_enabled']
    assert asset['tracked_metrics'] == ['hours','cycles']
    assert client.post(f"/api/assets/{asset['id']}/garmin/sync").status_code == 422
    sensor = post(client, '/assets', {'name':'Temperature sensor','tracked_metrics':[]})
    assert sensor['tracked_metrics'] == []
    assert not sensor['garmin_enabled']


def test_household_cycles_cascade_to_parts_and_rules(client):
    asset = post(client, '/assets', {'name':'Rice cooker','tracked_metrics':['cycles'],'offsets':{'cycles':20}})
    part = post(client, '/components', {'name':'Inner pot','asset_id':asset['id'],'in_use_since':OLD})
    post(client, '/rules', {'component_id':part['id'],'name':'Inspect coating','action':'service','metric':'cycles','threshold':10})
    post(client, '/readings', {'asset_id':asset['id'],'source':'manual','external_id':'cook-1','metric':'cycles','value':10,'mode':'delta','profile':'manual','occurred_at':'2021-01-01T00:00:00+00:00'})
    state = client.get('/api/state').json()
    assert state['assets'][0]['metrics']['cycles'] == 30
    assert state['components'][0]['metrics']['cycles'] == 10
    assert state['statuses'][0]['state'] == 'overdue'
    assert not state['assets'][0]['garmin_enabled']


def test_mapping_enables_garmin_and_edit_preserves_settings_for_old_clients(client):
    asset = post(client, '/assets', {'name':'Bike','tracked_metrics':['km','hours']})
    post(client, '/mappings', {'activity_type':'cycling','profile':'outdoor','asset_id':asset['id']})
    route = f"/api/assets/{asset['id']}"
    assert client.put(route,json={'name':'Bike','in_use_since':OLD}).status_code == 200
    saved = client.get('/api/state').json()['assets'][0]
    assert saved['garmin_enabled']
    assert saved['tracked_metrics'] == ['km','hours']
    assert client.put(route,json={'name':'Bike','in_use_since':OLD,'garmin_enabled':False}).status_code == 409


def test_old_backup_infers_garmin_only_for_mapped_assets(client,tmp_path):
    home = post(client, '/assets', {'name':'Coffee machine'})
    bike = post(client, '/assets', {'name':'Bike'})
    post(client, '/mappings', {'activity_type':'cycling','profile':'outdoor','asset_id':bike['id']})
    post(client, '/components', {'name':'Old part','in_use_since':OLD})
    backup = client.get('/api/export').json()
    for asset in backup['tables']['assets']:
        asset.pop('garmin_enabled'); asset.pop('tracked_metrics')
    backup['tables']['components'][0].pop('component_type')
    path = tmp_path/'backup.json'; path.write_text(json.dumps(backup),encoding='utf-8')
    with Session.begin() as db:
        for model in reversed(TABLES):
            db.query(model).delete()
    restore(path)
    state = client.get('/api/state').json()
    assert not state['assets'][0]['garmin_enabled']
    assert state['assets'][1]['garmin_enabled']
    assert state['components'][0]['component_type'] == ''


def test_upgrade_only_enables_existing_garmin_assets(client):
    from alembic import command
    from alembic.config import Config
    post(client, '/assets', {'name':'Appliance'})
    bike = post(client, '/assets', {'name':'Bike'})
    post(client, '/mappings', {'activity_type':'cycling','profile':'outdoor','asset_id':bike['id']})
    cfg = Config('backend/alembic.ini')
    command.downgrade(cfg, '0004')
    command.upgrade(cfg, 'head')
    assets = client.get('/api/state').json()['assets']
    assert not assets[0]['garmin_enabled']
    assert assets[1]['garmin_enabled']
    assert assets[1]['tracked_metrics'] == ['km','hours','cycles']
