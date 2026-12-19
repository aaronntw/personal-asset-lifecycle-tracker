import json

from backend.app.backup import restore
from backend.app.database import Session
from backend.app.models import TABLES
from backend.tests.test_api import OLD, activity, post, reading, setup_component

ARCHIVE = '2023-01-01T00:00:00+00:00'
BEFORE = '2022-01-01T00:00:00+00:00'


def test_archive_readings_component_reuse_and_restore(client):
    asset, part = setup_component(client)
    aid = asset['id']
    assert reading(client, aid, 10, BEFORE, 'before').is_success
    post(client, f'/assets/{aid}/archive', {'effective_at': ARCHIVE, 'close_installations': True})
    assert reading(client, aid, 20, ARCHIVE, 'cutoff').status_code == 409
    assert reading(client, aid, 5, '2022-06-01T00:00:00Z', 'late').is_success
    bike = post(client, '/assets', {'name': 'New bike'})
    post(client, f"/components/{part['id']}/install", {'asset_id': bike['id'], 'started_at': ARCHIVE})
    post(client, f'/assets/{aid}/restore', {})
    assert reading(client, aid, 20, ARCHIVE, 'cutoff').status_code == 409
    state = client.get('/api/state').json()
    assert state['assets'][0]['metrics']['km'] == 115
    assert state['components'][0]['metrics']['km'] == 15
    assert state['installations'][0]['ended_at'] == ARCHIVE


def test_garmin_resync_respects_archived_period_after_restore(client):
    bike = post(client, '/assets', {'name': 'Bike'})
    aid = bike['id']
    post(client, '/mappings', {'activity_type':'road_cycling', 'profile':'outdoor', 'asset_id':aid})
    post(client, '/garmin/import', [activity()])
    post(client, f'/assets/{aid}/archive', {'effective_at':ARCHIVE})
    post(client, f'/assets/{aid}/restore', {})
    later = {**activity(2), 'startTimeGMT':'2023-02-01 12:00:00'}
    post(client, '/garmin/import', [activity(distance=24000), later])
    state = client.get('/api/state').json()
    assert state['assets'][0]['metrics']['km'] == 24
    assert state['activities'][0]['asset_id'] is None


def test_ownership_and_archive_backup_round_trip(client, tmp_path):
    asset = post(client, '/assets', {'name':'Sensor', 'purchase_price':0, 'warranty_expiry':'2027-01-02'})
    aid = asset['id']
    assert client.put(f'/api/assets/{aid}', json={'name':'Hall sensor','in_use_since':OLD}).is_success
    post(client, f'/assets/{aid}/archive', {'effective_at':ARCHIVE})
    backup = client.get('/api/export').json()
    path = tmp_path / 'backup.json'
    path.write_text(json.dumps(backup))
    with Session.begin() as db:
        for model in reversed(TABLES):
            db.query(model).delete()
    restore(path)
    restored = client.get('/api/state').json()['assets'][0]
    assert restored['archived'] and restored['purchase_price'] == 0
    assert restored['warranty_expiry'] == '2027-01-02'


def test_archiving_suppresses_asset_and_attached_part_reminders(client):
    asset, part = setup_component(client)
    aid = asset['id']
    rule = {'name':'Inspection', 'metric':'days', 'threshold':1, 'action':'service'}
    post(client, '/asset-rules', {**rule, 'asset_id':aid})
    post(client, '/rules', {**rule, 'component_id':part['id']})
    post(client, '/notifications/evaluate', {})
    post(client, f'/assets/{aid}/archive', {'effective_at':ARCHIVE})
    post(client, '/notifications/evaluate', {})
    state = client.get('/api/state').json()
    assert [s['state'] for s in state['statuses']] == ['inactive', 'inactive']
    assert [n['status'] for n in state['notifications']] == ['suppressed', 'suppressed']
    assert state['installations'][0]['ended_at'] is None


def test_populated_upgrade(client):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from backend.app.database import engine
    cfg = Config('backend/alembic.ini')
    command.downgrade(cfg, '0008')
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO assets (name,category,offsets,notes,created_at,in_use_since)
                             VALUES ('Bike','Vehicle','{"km": 300}','',:at,:at)"""), {'at':OLD})
    command.upgrade(cfg, 'head')
    asset = client.get('/api/state').json()['assets'][0]
    assert not asset['archived'] and asset['purchase_price'] is None
    assert asset['metrics']['km'] == 300
