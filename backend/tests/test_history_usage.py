import httpx
import pytest
from backend.tests.test_api import post, OLD, activity
from backend.app.garmin import GarminClient, GarminError
from backend.tests.garmin_fixtures import TOKEN


def test_late_history_import_recalculates_staggered_components_and_time_basis(client):
    asset = post(client, '/assets', {'name':'Bike'})
    first = post(client, '/components', {'name':'Original','asset_id':asset['id'],'in_use_since':OLD})
    later = post(client, '/components', {'name':'Later','asset_id':asset['id'],'in_use_since':'2022-01-01T00:00:00+00:00'})
    post(client, '/mappings', {'activity_type':'road_cycling','profile':'outdoor','asset_id':asset['id']})
    rows = [dict(activity(1),duration=7200,movingDuration=3600,elapsedDuration=10800),
            dict(activity(2),startTimeGMT='2022-01-01 00:00:00',duration=3600,movingDuration=1800,elapsedDuration=7200)]
    post(client, '/garmin/import', rows)
    state = client.get('/api/state').json()
    assert state['assets'][0]['metrics']['hours'] == 3
    assert state['components'][0]['metrics']['km'] == 20
    assert state['components'][1]['metrics']['km'] == 10
    assert state['components'][1]['metrics']['hours'] == 1
    # Corrections replace the ledger event rather than accumulating wear twice.
    rows[1]['distance'] = 30000
    post(client, '/garmin/import', rows)
    assert client.get('/api/state').json()['components'][1]['metrics']['km'] == 30
    result = client.put(f"/api/assets/{asset['id']}",json={'name':'Bike','in_use_since':OLD,'time_basis':'moving'})
    assert result.status_code == 200
    state = client.get('/api/state').json()
    assert state['assets'][0]['metrics']['hours'] == 1.5
    assert state['components'][0]['metrics']['hours'] == 1.5
    assert state['components'][1]['metrics']['hours'] == .5


def test_mapping_new_activity_type_updates_preexisting_components_without_reimport(client):
    asset = post(client, '/assets', {'name':'Bike'})
    post(client, '/components', {'name':'Chain','asset_id':asset['id'],'in_use_since':OLD})
    post(client, '/garmin/import', [activity(), dict(activity(2),activityType={'typeKey':'cycling'})])
    assert client.get('/api/state').json()['garmin_import']['unassigned'] == 2
    post(client, '/mappings', {'activity_type':'road_cycling','profile':'outdoor','asset_id':asset['id']})
    post(client, '/mappings', {'activity_type':'cycling','profile':'outdoor','asset_id':asset['id']})
    state = client.get('/api/state').json()
    assert state['garmin_import']['unassigned'] == 0
    assert state['components'][0]['metrics']['km'] == 20
    assert state['components'][0]['metrics']['hours'] == 2
    assert state['assets'][0]['metrics']['cycles'] == 2


def test_short_pages_are_followed_until_empty_and_repeats_fail_closed():
    offsets = []
    def transport(request):
        if 'token' in request.url.path:
            return httpx.Response(200,text=TOKEN)
        offset = int(request.url.params['start']); offsets.append(offset)
        return httpx.Response(200,json={0:[activity(1),activity(2)],2:[activity(3)],3:[]}[offset])
    connector = GarminClient(transport=httpx.MockTransport(transport))
    assert len(connector.fetch('2020-01-01','2025-01-01',api_key='test-key')) == 3
    assert offsets == [0,2,3]
    def repeat(request):
        return httpx.Response(200,text=TOKEN) if 'token' in request.url.path else httpx.Response(200,json=[activity(1)])
    with pytest.raises(GarminError,match='repeated'):
        GarminClient(transport=httpx.MockTransport(repeat)).fetch('2020-01-01','2025-01-01',api_key='test-key')


def test_optional_default_gear_and_manual_overrides(client):
    from backend.tests.test_api import activity, post, setup_component

    bike, shoe = setup_component(client)
    key = {'activity_type':'cycling', 'profile':'outdoor'}
    assert post(client, '/mappings', key)['asset_id'] is None
    rides = [{**activity(i, 100110), 'activityType':{'typeKey':'cycling'}} for i in (1, 2)]
    post(client, '/garmin/import', rides)
    state = client.get('/api/state').json()
    assert 'cycling' in state['garmin_import']['activity_types']
    assert all(a['asset_id'] is None for a in state['activities'])
    manual_id = state['activities'][0]['id']
    assert client.put(f'/api/activities/{manual_id}', json={
        'asset_id':None, 'profile':'outdoor'}).is_success
    assert post(client, '/mappings', {**key, 'asset_id':bike['id']})['updated_activities'] == 1
    state = client.get('/api/state').json()
    assert state['components'][0]['metrics']['km'] == 100.11
    assert post(client, '/mappings', {**key, 'asset_id':None})['updated_activities'] == 1
    post(client, '/garmin/import', rides)
    state = client.get('/api/state').json()
    assert state['components'][0]['metrics'].get('km', 0) == 0
    assert all(a['asset_id'] is None for a in state['activities'])
    assert next(a for a in state['activities'] if a['id'] == manual_id)['assigned']
