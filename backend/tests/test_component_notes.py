import json
from alembic import command
from alembic.config import Config
from backend.app.database import Session
from backend.app.models import TABLES
from backend.app.backup import restore
from backend.tests.test_api import post, setup_component, OLD


def test_component_notes_edit_legacy_updates_clear_and_validation(client):
    part=post(client,'/components',{'name':'Sensor battery','in_use_since':OLD,'notes':'CR2450\nInstalled with new gasket.'})
    assert part['notes']=='CR2450\nInstalled with new gasket.'
    path=f"/api/components/{part['id']}"
    # Older clients do not send notes and must not erase the saved text.
    assert client.put(path,json={'name':part['name'],'created_at':OLD}).json()['notes']==part['notes']
    edited=client.put(path,json={'name':part['name'],'created_at':OLD,'notes':'Updated\nSecond line'})
    assert edited.status_code==200
    assert client.get('/api/state').json()['components'][0]['notes']=='Updated\nSecond line'
    assert client.put(path,json={'name':part['name'],'created_at':OLD,'notes':'x'*4001}).status_code==422
    assert client.put(path,json={'name':part['name'],'created_at':OLD,'notes':''}).json()['notes']==''


def test_component_notes_restore_new_and_old_backups(client,tmp_path):
    post(client,'/components',{'name':'Chain','notes':'Sizing: 112 links\nKeep the spare quick link.'})
    snapshot=client.get('/api/export').json()
    path=tmp_path/'notes.json'
    for legacy in (False,True):
        if legacy:snapshot['tables']['components'][0].pop('notes')
        path.write_text(json.dumps(snapshot),encoding='utf-8')
        with Session.begin() as db:
            for model in reversed(TABLES):db.query(model).delete()
        restore(path)
        assert client.get('/api/state').json()['components'][0]['notes']==('' if legacy else 'Sizing: 112 links\nKeep the spare quick link.')


def test_upgrade_component_notes_preserves_installations_and_replacement_history(client):
    asset,part=setup_component(client)
    cfg=Config('backend/alembic.ini')
    command.downgrade(cfg,'0006')
    command.upgrade(cfg,'head')
    state=client.get('/api/state').json()
    assert state['components'][0]['notes']==''
    assert state['installations'][0]['asset_id']==asset['id']
    assert client.put(f"/api/components/{part['id']}",json={'name':part['name'],'created_at':OLD,'notes':'Original part wear notes'}).status_code==200
    post(client,f"/components/{part['id']}/maintenance",{'action':'replace'})
    state=client.get('/api/state').json()
    assert state['components'][0]['notes']=='Original part wear notes'
    assert state['components'][1]['notes']==''
