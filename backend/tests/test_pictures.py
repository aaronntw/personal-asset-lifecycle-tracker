import io
import json
import pytest
from PIL import Image
from botocore.exceptions import ClientError
from sqlalchemy import select
from backend.app import pictures
from backend.app.database import Session
from backend.app.models import Picture, TABLES
from backend.app.backup import restore
from backend.tests.test_api import post, OLD


class FakeS3:
    def __init__(self):
        self.objects={};self.fail_put=False;self.fail_delete=False
    def put_object(self,**kw):
        if self.fail_put:
            raise ClientError({'Error':{'Code':'AccessDenied','Message':'private fixture detail'}},'PutObject')
        self.objects[(kw['Bucket'],kw['Key'])]=kw['Body']
    def get_object(self,**kw):
        if (kw['Bucket'],kw['Key']) not in self.objects:
            raise ClientError({'Error':{'Code':'NoSuchKey','Message':'private fixture detail'}},'GetObject')
        return {'Body':io.BytesIO(self.objects[(kw['Bucket'],kw['Key'])])}
    def delete_object(self,**kw):
        if self.fail_delete:
            raise ClientError({'Error':{'Code':'AccessDenied','Message':'private fixture detail'}},'DeleteObject')
        self.objects.pop((kw['Bucket'],kw['Key']),None)


@pytest.fixture
def store(client,monkeypatch):
    monkeypatch.setenv('S3_BUCKET','test-pictures')
    monkeypatch.setenv('S3_ACCESS_KEY_ID','test-access')
    monkeypatch.setenv('S3_SECRET_ACCESS_KEY','test-secret')
    value=FakeS3()
    monkeypatch.setattr(pictures,'storage_client',lambda:value)
    return value


def png():
    output=io.BytesIO();Image.new('RGB',(16,12),'green').save(output,format='PNG')
    return output.getvalue()


def upload(client,scope,id,data=None):
    return client.post(f'/api/{scope}/{id}/pictures',files={'file':('picture.png',png() if data is None else data,'image/png')})


def test_private_asset_and_component_pictures_upload_thumbnail_and_auth(client,store):
    asset=post(client,'/assets',{'name':'Sensor'})
    component=post(client,'/components',{'name':'Battery','in_use_since':OLD})
    assert upload(client,'assets',asset['id']).status_code==200
    assert upload(client,'components',component['id']).status_code==200
    state=client.get('/api/state').json()
    assert len(state['pictures'])==2 and len(store.objects)==4
    photo=state['pictures'][0]
    assert photo['asset_id']==asset['id'] and photo['component_id'] is None
    assert 'object_key' not in photo and 'bucket' not in photo
    assert 'test-secret' not in str(state)
    response=client.get(photo['url'])
    assert response.status_code==200 and response.headers['content-type']=='image/webp'
    assert response.headers['cache-control']=='no-store'
    assert Image.open(io.BytesIO(response.content)).format=='WEBP'
    assert client.get(photo['thumbnail_url']).status_code==200
    client.cookies.clear()
    assert client.get(photo['url']).status_code==401
    assert upload(client,'assets',asset['id']).status_code==401
    assert client.delete(f"/api/pictures/{photo['id']}").status_code==401


def test_invalid_and_over_limit_pictures_never_reach_storage(client,store,monkeypatch):
    asset=post(client,'/assets',{'name':'Camera'})
    assert upload(client,'assets',asset['id'],b'<svg><script>bad</script></svg>').status_code==422
    assert upload(client,'assets',asset['id'],b'not an image').status_code==422
    assert upload(client,'assets',999).status_code==404
    assert upload(client,'invalid',asset['id']).status_code==404
    monkeypatch.setattr(pictures,'MAX_BYTES',10)
    assert upload(client,'assets',asset['id']).status_code==422
    assert not store.objects


def test_picture_limit_and_dimensions(client,store,monkeypatch):
    asset=post(client,'/assets',{'name':'Sensor'})
    monkeypatch.setattr(pictures,'MAX_PIXELS',1)
    assert upload(client,'assets',asset['id']).status_code==422
    monkeypatch.setattr(pictures,'MAX_PIXELS',24_000_000)
    monkeypatch.setattr(pictures,'MAX_PICTURES',1)
    assert upload(client,'assets',asset['id']).status_code==200
    assert upload(client,'assets',asset['id']).status_code==409


def test_failed_upload_does_not_create_reference_or_expose_provider_details(client,store):
    asset=post(client,'/assets',{'name':'Sensor'})
    store.fail_put=True
    response=upload(client,'assets',asset['id'])
    assert response.status_code==502
    assert 'private fixture detail' not in response.text
    assert not client.get('/api/state').json()['pictures']
    assert not store.objects


def test_picture_removal_retries_storage_cleanup_and_owner_delete(client,store):
    asset=post(client,'/assets',{'name':'Sensor'})
    result=upload(client,'assets',asset['id']).json()
    store.fail_delete=True
    deleted=client.delete(f"/api/pictures/{result['id']}")
    assert deleted.status_code==200 and deleted.json()['cleanup_pending']
    assert client.get(f"/api/pictures/{result['id']}/content").status_code==404
    state=client.get('/api/state').json()
    assert not state['pictures'] and state['settings']['pictures']['cleanup_pending']==1
    assert client.post(f"/api/assets/{asset['id']}/maintenance",json={'action':'delete','confirm_name':asset['name']}).status_code==200
    with Session() as db:
        record=db.scalar(select(Picture))
        assert record.deleted and record.asset_id is None
        store.fail_delete=False
        pictures.cleanup_pictures(db)
        assert db.scalar(select(Picture)) is None
    assert not store.objects


def test_component_delete_queues_its_objects_without_deleting_parent_asset(client,store):
    asset=post(client,'/assets',{'name':'Sensor'})
    part=post(client,'/components',{'name':'Battery','asset_id':asset['id'],'in_use_since':OLD})
    upload(client,'components',part['id'])
    assert client.post(f"/api/components/{part['id']}/maintenance",json={'action':'delete','confirm_name':part['name']}).status_code==200
    state=client.get('/api/state').json()
    assert not state['pictures'] and state['assets']
    with Session() as db:pictures.cleanup_pictures(db)
    assert not store.objects


def test_storage_configuration_uses_minio_path_style_without_leaking_keys(client,monkeypatch):
    monkeypatch.setenv('S3_BUCKET','photos')
    monkeypatch.setenv('S3_ENDPOINT_URL','http://127.0.0.1:9000')
    monkeypatch.setenv('S3_ACCESS_KEY_ID','fake-access')
    monkeypatch.setenv('S3_SECRET_ACCESS_KEY','fake-secret')
    sdk=pictures.storage_client()
    assert sdk.meta.endpoint_url=='http://127.0.0.1:9000'
    assert sdk.meta.config.s3['addressing_style']=='path'
    assert sdk.meta.config.signature_version=='s3v4'
    assert 'fake-secret' not in str(pictures.storage_status())
    sdk.close()


def test_storage_not_configured_and_secrets_not_in_state(client):
    assert not pictures.storage_status()['configured']
    asset=post(client,'/assets',{'name':'No storage'})
    response=upload(client,'assets',asset['id'])
    assert response.status_code==503


def test_picture_references_restore_and_older_backups_without_pictures(client,store,tmp_path):
    asset=post(client,'/assets',{'name':'Camera'})
    upload(client,'assets',asset['id'])
    snapshot=client.get('/api/export').json()
    assert len(snapshot['tables']['pictures'])==1
    path=tmp_path/'pictures.json'
    for legacy in (False,True):
        if legacy:snapshot['tables'].pop('pictures')
        path.write_text(json.dumps(snapshot),encoding='utf-8')
        with Session.begin() as db:
            for model in reversed(TABLES):db.query(model).delete()
        restore(path)
        rows=client.get('/api/state').json()['pictures']
        if legacy:assert not rows
        else:assert client.get(rows[0]['url']).status_code==200
