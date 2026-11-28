import json
import httpx
import pytest
from sqlalchemy import select, text
from alembic import command
from alembic.config import Config
from backend.app.database import Session, engine, Base
from backend.app.models import Asset, Component, Installation, IntegrationCredential
from backend.app.credentials import garmin_key, cipher
from backend.app.garmin import client as garmin_client, GarminClient, TOKEN_PATH
from backend.app.backup import restore
from backend.tests.garmin_fixtures import TOKEN

OLD = '2020-01-01T00:00:00+00:00'


def asset(client, name='Bike', **kwargs):
    response = client.post('/api/assets', json={'name': name, 'in_use_since': OLD, **kwargs})
    assert response.status_code == 200, response.text
    return response.json()


def mock_auth(monkeypatch, status=200):
    requests = []
    def handle(request):
        requests.append(request)
        assert request.url.host == 'personal.connectapi.garmin.com'
        assert request.url.path == TOKEN_PATH
        return httpx.Response(status, text=TOKEN, headers={'Content-Type':'text/plain'})
    monkeypatch.setattr(garmin_client, 'client', httpx.Client(base_url='https://personal.connectapi.garmin.com', transport=httpx.MockTransport(handle)))
    return requests


def test_asset_required_date_and_reusable_categories(client):
    assert client.post('/api/assets', json={'name':'No date'}).status_code == 422
    assert client.post('/api/assets', json={'name':'Future','in_use_since':'2999-01-01T00:00:00Z'}).status_code == 422
    a = asset(client, category='Bicycle')
    b = asset(client, name='Second bike', category=a['category'])
    assert b['category'] == 'Bicycle'
    assert client.put(f"/api/assets/{a['id']}", json={'name':'Updated bike','category':'Bicycle','in_use_since':'2019-01-01T08:00:00+08:00'}).status_code == 200
    assert client.get('/api/state').json()['assets'][0]['in_use_since'] == '2019-01-01T00:00:00+00:00'


def test_component_create_assign_and_edit_preserve_history(client):
    a = asset(client)
    response = client.post('/api/components', json={'name':'Chain','created_at':OLD,'asset_id':a['id']})
    assert response.status_code == 200, response.text
    component = response.json()
    installations = client.get('/api/state').json()['installations']
    assert len(installations) == 1 and installations[0]['started_at'] == OLD
    assert client.put(f"/api/components/{component['id']}",json={'name':'Renamed chain','created_at':OLD,'asset_id':a['id']}).status_code == 200
    assert len(client.get('/api/state').json()['installations']) == 1
    b = asset(client, name='Second bike')
    assert client.put(f"/api/components/{component['id']}",json={'name':'Chain','created_at':OLD,'asset_id':b['id']}).status_code == 200
    installations = client.get('/api/state').json()['installations']
    assert installations[0]['ended_at'] and installations[1]['asset_id'] == b['id']
    assert client.put(f"/api/components/{component['id']}",json={'name':'Chain','created_at':OLD,'asset_id':None}).status_code == 200
    assert all(i['ended_at'] for i in client.get('/api/state').json()['installations'])


def test_component_optional_assignment_and_transaction_rollback(client):
    response = client.post('/api/components',json={'name':'Spare chain','created_at':OLD,'asset_id':None})
    assert response.status_code == 200
    assert client.get('/api/state').json()['installations'] == []
    assert client.post('/api/components',json={'name':'Invalid asset','created_at':OLD,'asset_id':9999}).status_code == 404
    assert len(client.get('/api/state').json()['components']) == 1


def test_component_duplicate_is_an_independent_record(client):
    a = asset(client)
    values = {'name':'Tyre','created_at':OLD,'asset_id':a['id'],'offsets':{'km':150},'profiles':['outdoor']}
    original = client.post('/api/components',json=values).json()
    duplicate = client.post('/api/components',json={**values,'name':'Rear tyre','offsets':{'km':100}}).json()
    assert duplicate['id'] != original['id']
    state = client.get('/api/state').json()
    assert len(state['installations']) == 2
    assert state['components'][0]['offsets']['km'] == 150
    assert state['components'][1]['offsets']['km'] == 100


def test_garmin_saved_key_encrypted_verified_and_not_exported(client, monkeypatch):
    requests = mock_auth(monkeypatch)
    key = 'fixture-personal-key'
    response = client.post('/api/garmin/credentials', json={'api_key':key})
    assert response.status_code == 200, response.text
    assert response.json()['authenticated'] and response.json()['source'] == 'web'
    assert requests[0].headers['Authorization'] == 'ApiKey ' + key
    with Session() as db:
        credential = db.get(IntegrationCredential,'garmin')
        assert key not in credential.encrypted_value
        assert garmin_key(db) == key
    for url in ('/api/state','/api/export'):
        public = client.get(url).text
        assert key not in public and TOKEN not in public
        assert 'encrypted_value' not in public
    assert client.post('/api/garmin/credentials', json={}).status_code == 200
    assert len(requests) == 2  # Re-authentication bypasses a cached token.
    assert client.delete('/api/garmin/credentials').json()['configured'] is False


def test_garmin_bad_new_key_does_not_replace_working_key(client, monkeypatch):
    mock_auth(monkeypatch)
    assert client.post('/api/garmin/credentials',json={'api_key':'working-fixture'}).status_code == 200
    mock_auth(monkeypatch,401)
    response = client.post('/api/garmin/credentials',json={'api_key':'bad-fixture'})
    assert response.status_code == 502 and 'bad-fixture' not in response.text
    with Session() as db:
        assert garmin_key(db) == 'working-fixture'
    assert client.post('/api/garmin/credentials',json={}).status_code == 502
    assert not client.get('/api/state').json()['settings']['garmin']['authenticated']


def test_garmin_environment_auth_and_source_fallback(client,monkeypatch):
    monkeypatch.setenv('GARMIN_API_KEY','environment-fixture')
    requests = mock_auth(monkeypatch)
    assert client.get('/api/state').json()['settings']['garmin']['source'] == 'environment'
    assert client.post('/api/garmin/credentials',json={}).json()['authenticated']
    assert requests[-1].headers['Authorization'] == 'ApiKey environment-fixture'
    client.post('/api/garmin/credentials',json={'api_key':'web-fixture'})
    assert client.delete('/api/garmin/credentials').json()['source'] == 'environment'
    with Session() as db:
        assert garmin_key(db) == 'environment-fixture'


def test_garmin_key_rotation_invalidates_token_cache():
    requests = []
    def handle(request):
        requests.append(request)
        return httpx.Response(200,text=TOKEN)
    gc = GarminClient(httpx.MockTransport(handle))
    gc.access_token('first')
    gc.access_token('first')
    gc.access_token('second')
    assert len(requests) == 2


def test_garmin_secret_change_recovers_without_leaking_key(client,monkeypatch):
    from backend.app import config
    mock_auth(monkeypatch)
    client.post('/api/garmin/credentials',json={'api_key':'fixture-personal-key'})
    monkeypatch.setattr(config,'SECRET','different-secret-at-least-32-characters')
    # Existing cookie was signed with the old secret, so sign in again.
    client.post('/api/auth/login',json={'username':'admin','password':'test-only-password'})
    status = client.get('/api/state').json()['settings']['garmin']
    assert status['configured'] and not status['authenticated']
    assert 'decrypt' in status['error']
    assert client.post('/api/garmin/credentials',json={'api_key':'replacement-fixture'}).status_code == 200


def test_garmin_credential_endpoint_requires_owner_session(client,monkeypatch):
    mock_auth(monkeypatch)
    client.cookies.clear()
    assert client.post('/api/garmin/credentials',json={'api_key':'test'}).status_code == 401
    assert client.delete('/api/garmin/credentials').status_code == 401


def test_upgrade_preserves_asset_dates(client):
    # Exercise a populated v0.1 database through the real migration chain.
    Base.metadata.drop_all(engine)
    with engine.begin() as db:
        db.exec_driver_sql('DROP TABLE IF EXISTS alembic_version')
    cfg = Config('backend/alembic.ini')
    command.upgrade(cfg,'0001')
    with engine.begin() as db:
        db.execute(text("INSERT INTO assets (name,category,offsets,created_at,notes) VALUES (:name,:category,:offsets,:created,:notes)"),
                   {'name':'Existing bike','category':'Bicycle','offsets':'{}','created':OLD,'notes':''})
        asset_id = db.execute(text("SELECT id FROM assets WHERE name = 'Existing bike'")).scalar_one()
        db.execute(text("INSERT INTO components (name,parent_id,profiles,offsets,created_at,retired) VALUES (:name,NULL,:profiles,:offsets,:created,:retired)"),
                   {'name':'Existing chain','profiles':'[]','offsets':'{}','created':OLD,'retired':False})
        component_id = db.execute(text("SELECT id FROM components WHERE name = 'Existing chain'")).scalar_one()
        db.execute(text("INSERT INTO installations (component_id,asset_id,started_at) VALUES (:component,:asset,:started)"),
                   {'component':component_id,'asset':asset_id,'started':OLD})
    command.upgrade(cfg,'head')
    with Session() as db:
        assert db.scalar(select(Asset)).in_use_since == OLD
        assert db.scalar(select(Asset)).time_basis == 'timer'
        assert db.scalar(select(Component)).component_type == ''
        assert db.scalar(select(Installation)).asset_id == asset_id


def test_component_date_inherits_asset_unless_explicitly_overridden(client):
    a = asset(client)
    inherited = client.post('/api/components',json={'name':'Inherited','asset_id':a['id']})
    assert inherited.status_code == 200
    assert inherited.json()['created_at'] == OLD
    override = '2022-01-01T00:00:00+00:00'
    explicit = client.post('/api/components',json={'name':'Explicit','asset_id':a['id'],'created_at':override})
    assert explicit.status_code == 200
    assert explicit.json()['created_at'] == override


def test_garmin_validation_never_echoes_key(client):
    key = 'sensitive-fixture-' * 400
    response = client.post('/api/garmin/credentials', json={'api_key':key})
    assert response.status_code == 422
    assert 'sensitive-fixture-' not in response.text


def test_sync_uses_web_saved_key(client,monkeypatch):
    mock_auth(monkeypatch)
    assert client.post('/api/garmin/credentials',json={'api_key':'web-sync-fixture'}).status_code == 200
    received = []
    def fetch(start,end,api_key=None):
        received.append(api_key)
        return []
    monkeypatch.setattr(garmin_client,'fetch',fetch)
    assert client.post('/api/garmin/sync?start_date=2020-01-01&end_date=2020-01-02').status_code == 200
    assert received == ['web-sync-fixture']


def test_legacy_portable_backup_backfills_asset_date(client,tmp_path):
    from backend.app.models import TABLES
    asset(client)
    snapshot = client.get('/api/export').json()
    snapshot['tables']['assets'][0].pop('in_use_since')
    path = tmp_path / 'v010-export.json'
    path.write_text(json.dumps(snapshot), encoding='utf-8')
    with Session.begin() as db:
        for model in reversed(TABLES):
            db.query(model).delete()
    restore(path)
    assert client.get('/api/state').json()['assets'][0]['in_use_since'] == snapshot['tables']['assets'][0]['created_at']
