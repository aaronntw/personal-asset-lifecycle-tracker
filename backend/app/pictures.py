"""Private pictures: authenticated app proxy over configurable S3 storage."""
import io
import os
import uuid
from urllib.parse import urlsplit
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select, func, update
from .database import session
from .models import Asset, Component, Picture
from .security import authenticated
from .config import secret

MAX_BYTES = 8 * 1024 * 1024
MAX_PICTURES = 12
MAX_PIXELS = 24_000_000
router = APIRouter(prefix='/api', dependencies=[Depends(authenticated)])


def storage_status():
    try:
        configured = bool(os.getenv('S3_BUCKET') and secret('S3_ACCESS_KEY_ID') and secret('S3_SECRET_ACCESS_KEY'))
    except OSError:
        configured = False
    return {'configured':configured,'max_bytes':MAX_BYTES,'max_pictures':MAX_PICTURES}


def storage_client():
    if not storage_status()['configured']:
        raise HTTPException(503,'Picture storage is not configured. Set the S3 bucket, endpoint and server credentials.')
    endpoint = os.getenv('S3_ENDPOINT_URL') or None
    if endpoint:
        parsed = urlsplit(endpoint)
        if parsed.scheme not in ('https','http') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise HTTPException(503,'Set a valid HTTP(S) S3 endpoint without embedded credentials')
    if os.getenv('S3_ADDRESSING_STYLE','path') not in ('path','virtual','auto'):
        raise HTTPException(503,'S3 addressing style must be path, virtual or auto')
    return boto3.client('s3',endpoint_url=endpoint,region_name=os.getenv('S3_REGION','us-east-1'),
        aws_access_key_id=secret('S3_ACCESS_KEY_ID'),aws_secret_access_key=secret('S3_SECRET_ACCESS_KEY'),
        aws_session_token=secret('S3_SESSION_TOKEN') or None,
        config=Config(signature_version='s3v4',connect_timeout=5,read_timeout=15,retries={'max_attempts':1},
                      request_checksum_calculation='when_required',response_checksum_validation='when_required',
                      s3={'addressing_style':os.getenv('S3_ADDRESSING_STYLE','path')}))


def picture_rows(db):
    return [{'id':p.id,'asset_id':p.asset_id,'component_id':p.component_id,'filename':p.filename,
             'size':p.size,'created_at':p.created_at,'url':f'/api/pictures/{p.id}/content',
             'thumbnail_url':f'/api/pictures/{p.id}/content?thumbnail=true'}
            for p in db.scalars(select(Picture).where(Picture.deleted == False).order_by(Picture.id))]


def owner(db, scope, id, lock=False):
    model = {'assets':Asset,'components':Component}.get(scope)
    if not model:
        raise HTTPException(404,'Picture owner not found')
    if lock:
        db.execute(update(model).where(model.id == id).values(id=model.id))
    item = db.get(model,id)
    if not item:
        raise HTTPException(404,'Picture owner not found')
    return item, Picture.asset_id if scope == 'assets' else Picture.component_id


def normalize_picture(data):
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(422,'Choose a picture no larger than 8 MiB')
    try:
        with Image.open(io.BytesIO(data),formats=['JPEG','PNG','WEBP']) as source:
            if source.width * source.height > MAX_PIXELS:
                raise HTTPException(422,'Picture must be no larger than 24 megapixels')
            if getattr(source,'is_animated',False):
                raise HTTPException(422,'Choose a still JPEG, PNG or WebP picture')
            image = ImageOps.exif_transpose(source)
            image.thumbnail((2400,2400))
            image = image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB')
            output = io.BytesIO()
            # Re-encode pixels without EXIF, embedded scripts, or original metadata.
            image.save(output,format='WEBP',quality=85,method=4,exif=b'')
            result = output.getvalue()
            if len(result) > MAX_BYTES:
                raise HTTPException(422,'Picture is too large after processing')
            return result
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError):
        raise HTTPException(422,'Choose a valid JPEG, PNG or WebP picture') from None


def thumbnail_bytes(data):
    with Image.open(io.BytesIO(data)) as image:
        image.thumbnail((320,320))
        output = io.BytesIO()
        image.save(output,format='WEBP',quality=75)
        return output.getvalue()


def thumbnail_key(key):
    return key.removesuffix('.webp')+'-thumb.webp'


@router.post('/{scope}/{id}/pictures')
def upload_picture(scope: str,id: int,file: UploadFile = File(...),db=Depends(session)):
    _, column = owner(db,scope,id,lock=True)
    if db.scalar(select(func.count()).select_from(Picture).where(column == id,Picture.deleted == False)) >= MAX_PICTURES:
        raise HTTPException(409,'Each asset or component can have up to 12 pictures')
    data = normalize_picture(file.file.read(MAX_BYTES+1))
    client = storage_client()
    bucket = os.environ['S3_BUCKET']
    prefix = os.getenv('S3_PREFIX','personal-asset-lifecycle-tracker').strip('/')
    if len(prefix)>350:
        raise HTTPException(503,'Set an S3 prefix no longer than 350 characters')
    key = f'{prefix}/pictures/{uuid.uuid4().hex}.webp'
    filename = (file.filename or 'Picture').replace('\\','/').split('/')[-1][:200] or 'Picture'
    picture = Picture(asset_id=id if scope == 'assets' else None,component_id=id if scope == 'components' else None,
                      filename=filename,object_key=key,bucket=bucket,size=len(data))
    try:
        client.put_object(Bucket=bucket,Key=key,Body=data,ContentType='image/webp')
        client.put_object(Bucket=bucket,Key=thumbnail_key(key),Body=thumbnail_bytes(data),ContentType='image/webp')
    except (BotoCoreError,ClientError):
        for object_key in (key,thumbnail_key(key)):
            try:
                client.delete_object(Bucket=bucket,Key=object_key)
            except (BotoCoreError,ClientError):
                pass
        raise HTTPException(502,'Picture storage did not accept the upload. Check the endpoint, bucket and permissions.') from None
    try:
        db.add(picture)
        db.commit()
    except Exception:
        db.rollback()
        for object_key in (key,thumbnail_key(key)):
            try:
                client.delete_object(Bucket=bucket,Key=object_key)
            except (BotoCoreError,ClientError):
                pass
        raise
    return {'id':picture.id}


@router.get('/pictures/{id}/content')
def picture_content(id: int,thumbnail: bool=False,db=Depends(session)):
    picture = db.get(Picture,id)
    if not picture or picture.deleted:
        raise HTTPException(404,'Picture not found')
    try:
        response = storage_client().get_object(Bucket=picture.bucket,Key=thumbnail_key(picture.object_key) if thumbnail else picture.object_key)
        body = response['Body']
        try:
            data = body.read(MAX_BYTES+1)
        finally:
            body.close()
    except (BotoCoreError,ClientError):
        raise HTTPException(502,'Picture is unavailable from storage; check the bucket and connection') from None
    if len(data) > MAX_BYTES:
        raise HTTPException(502,'Stored picture exceeds the supported size')
    return Response(data,media_type='image/webp',headers={'Content-Disposition':'inline; filename="picture.webp"'})


def mark_owner_pictures_deleted(db,scope,id):
    column = Picture.asset_id if scope == 'assets' else Picture.component_id
    for picture in db.scalars(select(Picture).where(column == id)):
        picture.deleted,picture.asset_id,picture.component_id = True,None,None
    db.flush()


def cleanup_pictures(db, picture_id=None):
    query = select(Picture).where(Picture.deleted == True)
    if picture_id is not None:
        query = query.where(Picture.id == picture_id)
    for picture in db.scalars(query.limit(20)):
        try:
            client = storage_client()
            client.delete_object(Bucket=picture.bucket,Key=picture.object_key)
            client.delete_object(Bucket=picture.bucket,Key=thumbnail_key(picture.object_key))
        except (BotoCoreError,ClientError,HTTPException):
            picture.cleanup_error = 'Object deletion pending; check S3 configuration and permissions'
        else:
            db.delete(picture)
        db.commit()


@router.delete('/pictures/{id}')
def remove_picture(id: int,db=Depends(session)):
    picture = db.get(Picture,id)
    if not picture:
        raise HTTPException(404,'Picture not found')
    picture.deleted = True
    db.commit()
    cleanup_pictures(db,id)
    return {'deleted_picture':id,'cleanup_pending':db.get(Picture,id) is not None}


@router.post('/pictures/cleanup')
def retry_cleanup(db=Depends(session)):
    cleanup_pictures(db)
    return {'cleanup_pending':db.scalar(select(func.count()).select_from(Picture).where(Picture.deleted == True))}
