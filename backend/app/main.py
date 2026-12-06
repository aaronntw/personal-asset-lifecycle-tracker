import os
import math
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import FastAPI, Depends, HTTPException, Request, Response, Query
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DBSession
from . import config, schemas as s
from .database import Session, session
from .models import (Asset, Component, Installation, Rule, Inventory, StockMove, Maintenance,
                     Reading, Activity, Mapping, Notification, JobState, IntegrationCredential, AssetRule, AssetMaintenance, DeviceState, Picture, TABLES, now)
from .security import authenticated, ingest_authenticated, check_origin, login_allowed, signer
from .lifecycle import asset_metrics, component_metrics, rule_status, garmin_totals, asset_rule_status, device_status
from .garmin import client, import_rows, reconcile, GarminError, apply_mappings, import_coverage
from .notifications import evaluate
from .credentials import garmin_key, garmin_status, cipher, fingerprint
from .access_logging import configure_access_logs
from .pictures import router as pictures_router, picture_rows, storage_status, mark_owner_pictures_deleted


@asynccontextmanager
async def lifespan(app):
    if len(config.SECRET) < 32 or len(config.PASSWORD) < 12:
        raise RuntimeError('Set APP_SECRET_KEY (32+ characters) and WEB_AUTH_PASSWORD (12+ characters)')
    configure_access_logs()
    scheduler = None
    if os.getenv('SCHEDULER_ENABLED', 'true').lower() == 'true':
        from .scheduler import start
        scheduler = start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title='Personal Asset Lifecycle Tracker', version='0.6.0', lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(pictures_router)


@app.middleware('http')
async def limits(request, call_next):
    # Nginx also enforces an actual body limit, including chunked requests.
    length = request.headers.get('content-length', '0')
    if not length.isdigit() or int(length) > 10_000_000:
        return JSONResponse({'detail': 'Request too large'}, status_code=413)
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@app.exception_handler(IntegrityError)
async def integrity_error(request, exc):
    return JSONResponse({'detail': 'Conflicting record or invalid reference'}, status_code=409)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not echo submitted secrets in validation responses.
    return JSONResponse({'detail': [{key: error[key] for key in ('loc', 'msg', 'type')}
                                    for error in exc.errors()]}, status_code=422)


def row(obj):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


def get(db, model, id):
    obj = db.get(model, id)
    if obj is None:
        raise HTTPException(404, 'Record not found')
    return obj


def save(db, obj):
    db.add(obj)
    db.commit()
    return row(obj)


def lock(db, model, id):
    # UPDATE obtains a write lock on SQLite too; SELECT FOR UPDATE is ignored there.
    db.execute(update(model).where(model.id == id).values(id=model.id))
    return get(db, model, id)


@app.get('/api/health')
def health(db: DBSession = Depends(session)):
    db.execute(text('SELECT 1'))
    return {'status': 'ok', 'version': os.getenv('APP_VERSION', '0.6.0')}


@app.post('/api/auth/login')
def login(body: s.Login, request: Request, response: Response):
    check_origin(request)
    login_allowed(request, body.username, body.password)
    response.set_cookie('session', signer().dumps(config.USERNAME), httponly=True,
                        secure=config.SECURE_COOKIE, samesite='strict', max_age=43200, path='/')
    return {'username': config.USERNAME}


@app.post('/api/auth/logout', dependencies=[Depends(authenticated)])
def logout(response: Response):
    response.delete_cookie('session', path='/')
    return {'ok': True}


@app.get('/api/state', dependencies=[Depends(authenticated)])
def state(db: DBSession = Depends(session)):
    assets = [{**row(a), 'archived': a.archived, 'metrics': asset_metrics(db, a), 'garmin':garmin_totals(db,a), 'device':device_status(db,a)} for a in db.scalars(select(Asset).order_by(Asset.id))]
    components = []
    for c in db.scalars(select(Component).order_by(Component.id)):
        active = db.scalar(select(Installation).where(Installation.component_id == c.id, Installation.ended_at == None))
        components.append({**row(c), 'in_use_since': active.started_at if active else c.created_at,
                           'metrics': component_metrics(db, c)})
    return dict(assets=assets, components=components, garmin_import=import_coverage(db), pictures=picture_rows(db),
                **{m.__tablename__: [row(x) for x in db.scalars(select(m))] for m in
                   [Installation, Rule, Inventory, StockMove, Maintenance, Mapping, Notification, JobState, AssetRule, AssetMaintenance]},
                activities=[row(x) for x in db.scalars(select(Activity).order_by(Activity.occurred_at.desc()).limit(1000))],
                readings=[row(x) for x in db.scalars(select(Reading).order_by(Reading.occurred_at.desc()).limit(100))],
                statuses=[rule_status(db, r) for r in db.scalars(select(Rule))]+[asset_rule_status(db,r) for r in db.scalars(select(AssetRule))],
                settings={'timezone': os.getenv('TZ', 'Asia/Kuala_Lumpur'), 'currency': 'MYR',
                          'pictures':{**storage_status(),'cleanup_pending':len(list(db.scalars(select(Picture.id).where(Picture.deleted == True))))},
                          'garmin_configured': garmin_status(db)['configured'],
                          'garmin': garmin_status(db),
                          'ha_notifications_configured': bool(config.secret('HA_NOTIFICATION_WEBHOOK_URL'))})


@app.post('/api/assets', dependencies=[Depends(authenticated)])
def add_asset(body: s.AssetInput, db: DBSession = Depends(session)):
    if body.in_use_since > now():
        raise HTTPException(422, 'In-use date cannot be in the future')
    result = save(db, Asset(**body.model_dump()))
    result.pop('archive_periods')
    return result


@app.put('/api/assets/{id}', dependencies=[Depends(authenticated)])
def edit_asset(id: int, body: s.AssetInput, db: DBSession = Depends(session)):
    obj = get(db, Asset, id)
    for name in ('purchase_date','purchase_price','warranty_expiry','disposal_date','disposal_method','disposal_proceeds','template','location','model','battery_type','ha_battery_entity','ha_availability_entity'):
        if name not in body.model_fields_set:
            setattr(body,name,getattr(obj,name))
    if 'garmin_enabled' not in body.model_fields_set:
        body.garmin_enabled = obj.garmin_enabled
    if 'tracked_metrics' not in body.model_fields_set:
        body.tracked_metrics = obj.tracked_metrics
    if not body.garmin_enabled and (db.scalar(select(Mapping.id).where(Mapping.asset_id == id)) or db.scalar(select(Activity.id).where(Activity.asset_id == id))):
        raise HTTPException(409, 'This asset has Garmin mappings or assigned activities. Reassign them before disabling Garmin.')
    if body.in_use_since > now():
        raise HTTPException(422, 'In-use date cannot be in the future')
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    result = save(db, obj)
    result.pop('archive_periods')
    return result


@app.post('/api/assets/{id}/archive', dependencies=[Depends(authenticated)])
def archive_asset(id: int, body: s.ArchiveInput, db: DBSession = Depends(session)):
    asset = lock(db, Asset, id)
    at = body.effective_at
    if asset.archived:
        raise HTTPException(409, 'Asset is already archived')
    if at > now() or at < asset.in_use_since or (asset.archive_periods and at < asset.archive_periods[-1]['end']):
        raise HTTPException(422, 'Choose an archive time within the current active period')
    for model, column in ((Reading, Reading.occurred_at), (Activity, Activity.occurred_at),
                          (DeviceState, DeviceState.occurred_at), (Installation, Installation.started_at)):
        if db.scalar(select(model.id).where(model.asset_id == id, column >= at)):
            raise HTTPException(409, 'Choose an archive time after the latest recorded usage or installation')
    installed = list(db.scalars(select(Installation).where(Installation.asset_id == id, Installation.ended_at == None)))
    attached = {item.component_id for item in installed}
    for item in db.scalars(select(Notification).where(Notification.status.in_(['pending','failed']))):
        payload = item.payload
        if payload.get('event') == 'maintenance_due' and (payload.get('asset_id') == id or payload.get('component_id') in attached):
            item.status = 'suppressed'
    if body.close_installations:
        for item in installed:
            item.ended_at = at
    asset.archive_periods = [*asset.archive_periods, {'start': at, 'end': None}]
    return save(db, asset)


@app.post('/api/assets/{id}/restore', dependencies=[Depends(authenticated)])
def restore_asset(id: int, db: DBSession = Depends(session)):
    asset = lock(db, Asset, id)
    if not asset.archived:
        raise HTTPException(409, 'Asset is already active')
    asset.archive_periods = [*asset.archive_periods[:-1], {**asset.archive_periods[-1], 'end': now()}]
    return save(db, asset)


@app.post('/api/asset-rules', dependencies=[Depends(authenticated)])
def add_asset_rule(body: s.AssetRuleInput, db: DBSession = Depends(session)):
    get(db,Asset,body.asset_id)
    if body.direction == 'lte' and body.metric != 'condition':
        raise HTTPException(422,'Lower-bound rules require condition/battery level')
    return save(db,AssetRule(**body.model_dump(exclude={'component_id'})))


@app.put('/api/asset-rules/{id}', dependencies=[Depends(authenticated)])
def edit_asset_rule(id: int, body: s.AssetRuleInput, db: DBSession = Depends(session)):
    obj = get(db,AssetRule,id)
    if body.asset_id != obj.asset_id:
        raise HTTPException(422,'Rule asset cannot change')
    if body.direction == 'lte' and body.metric != 'condition':
        raise HTTPException(422,'Lower-bound rules require condition/battery level')
    for name,value in body.model_dump(exclude={'component_id'}).items():
        setattr(obj,name,value)
    return save(db,obj)


@app.post('/api/assets/{id}/maintenance', dependencies=[Depends(authenticated)])
def asset_maintenance(id: int, body: s.AssetMaintenanceInput, db: DBSession = Depends(session)):
    asset = lock(db,Asset,id)
    if body.action == 'inspect' and body.inventory_id is not None:
        raise HTTPException(422,'Inspections cannot consume inventory; use service or replacement when stock is used')
    if body.action == 'delete':
        if body.confirm_name != asset.name:
            raise HTTPException(422,'Type the asset name exactly to confirm permanent deletion')
        if body.rule_id or body.inventory_id or body.cost:
            raise HTTPException(422,'Deletion cannot consume stock, reset a rule or record a cost')
        if db.scalar(select(Installation.id).where(Installation.asset_id == id)):
            raise HTTPException(409,'Asset has component installation history, including removed or retired components. Delete the linked components first, or keep this asset to preserve their history.')
        mark_owner_pictures_deleted(db,'assets',id)
        # Keep imported activity records and manual-assignment preferences.
        # Removing this asset's mapping prevents future automatic assignment here.
        for activity in db.scalars(select(Activity).where(Activity.asset_id == id)):
            activity.asset_id = None
        for notification in db.scalars(select(Notification)):
            if notification.payload.get('asset_id') == id:
                db.delete(notification)
        db.flush()
        for model in (AssetMaintenance,AssetRule,DeviceState,Reading,Mapping):
            for item in db.scalars(select(model).where(model.asset_id == id)):
                db.delete(item)
            db.flush()
        db.delete(asset)
        db.commit()
        return {'deleted_id':id,'deleted_type':'asset'}
    at = care_timestamp(body.occurred_at,asset.in_use_since)
    if body.rule_id:
        rule = get(db,AssetRule,body.rule_id)
        if rule.asset_id != id or rule.action != body.action:
            raise HTTPException(422,'Rule does not match this asset and action')
    elif body.action == 'service' and not body.title:
        raise HTTPException(422,'Choose the care rule to reset')
    if body.inventory_id:
        stock_move(db,body.inventory_id,-body.quantity,0,'Asset care: '+asset.name,at)
    event = AssetMaintenance(asset_id=id,title=body.title,rule_id=body.rule_id,action=body.action,note=body.note,cost=body.cost,created_at=at)
    db.add(event)
    db.flush()
    evaluate(db)
    db.commit()
    return row(event)


@app.post('/api/ha/states', dependencies=[Depends(ingest_authenticated)])
def ha_device_state(body: s.HAStateInput, db: DBSession = Depends(session)):
    if body.occurred_at > now():
        raise HTTPException(422,'Future state updates are not allowed')
    assets = list(db.scalars(select(Asset).where((Asset.ha_battery_entity == body.entity_id) | (Asset.ha_availability_entity == body.entity_id))))
    if not assets:
        raise HTTPException(404,'No asset is linked to this entity')
    count = 0
    for asset in assets:
        lock(db,Asset,asset.id)
        if asset.archived_at(body.occurred_at):
            raise HTTPException(409, 'Asset was archived at the device state time')
        for kind,entity in [('battery',asset.ha_battery_entity),('availability',asset.ha_availability_entity)]:
            if entity != body.entity_id:
                continue
            value = body.state.strip().lower()
            if kind == 'battery':
                if value not in ('unknown','unavailable'):
                    try:
                        numeric = float(value)
                    except ValueError:
                        raise HTTPException(422,'Battery state must be a percentage from 0 to 100, unknown or unavailable') from None
                    if not math.isfinite(numeric) or not 0 <= numeric <= 100:
                        raise HTTPException(422,'Battery percentage must be between 0 and 100')
                    value = str(numeric)
            else:
                states = {'on':'available','true':'available','online':'available','available':'available',
                          'off':'unavailable','false':'unavailable','offline':'unavailable','unavailable':'unavailable','unknown':'unknown'}
                if value not in states:
                    raise HTTPException(422,'Availability must be on/off, true/false, online/offline, available/unavailable or unknown')
                value = states[value]
            item = db.scalar(select(DeviceState).where(DeviceState.asset_id == asset.id,DeviceState.kind == kind))
            if item and item.entity_id == entity:
                if body.occurred_at < item.occurred_at or (body.occurred_at == item.occurred_at and item.state != value):
                    raise HTTPException(409,'Stale or conflicting device state')
            else:
                item = item or DeviceState(asset_id=asset.id,kind=kind)
                item.last_seen = None
            item.entity_id,item.state,item.occurred_at = entity,value,body.occurred_at
            if (kind == 'battery' and value not in ('unknown','unavailable')) or (kind == 'availability' and value == 'available'):
                item.last_seen = body.occurred_at
            db.add(item)
            count += 1
    db.flush()
    evaluate(db)
    db.commit()
    return {'updated':count}


@app.post('/api/components', dependencies=[Depends(authenticated)])
def add_component(body: s.ComponentInput, db: DBSession = Depends(session)):
    if body.in_use_since is not None:
        body.created_at = body.in_use_since
    elif body.asset_id is not None and 'created_at' not in body.model_fields_set:
        body.created_at = get(db, Asset, body.asset_id).in_use_since
    if body.created_at > now():
        raise HTTPException(422, 'Component start date cannot be in the future')
    if body.parent_id:
        if get(db, Component, body.parent_id).retired:
            raise HTTPException(409, 'A retired component cannot be a parent')
    component = Component(**body.model_dump(exclude={'asset_id', 'installed_at', 'in_use_since'}))
    db.add(component)
    db.flush()
    if body.asset_id is not None:
        record_installation(db, component, body.asset_id, body.in_use_since or body.installed_at or body.created_at)
    return save(db, component)


def record_installation(db, component, asset_id, started_at=None):
    id = component.id
    asset = lock(db, Asset, asset_id)
    if asset.archived or asset.archived_at(started_at or now()):
        raise HTTPException(409, 'Cannot install on an archived asset')
    if component.retired:
        raise HTTPException(409, 'Retired components cannot be installed')
    if component.parent_id:
        parent_install = db.scalar(select(Installation).where(Installation.component_id == component.parent_id, Installation.ended_at == None))
        if not parent_install or parent_install.asset_id != asset_id:
            raise HTTPException(409, 'Install the parent on this asset first')
        if started_at and started_at < parent_install.started_at:
            raise HTTPException(409, 'Child installation cannot precede the parent installation')
    children = list(db.scalars(select(Component).where(Component.parent_id == id)))
    if any(db.scalar(select(Installation.id).where(Installation.component_id == c.id, Installation.ended_at == None)) for c in children):
        raise HTTPException(409, 'Remove child components before transferring their parent')
    at = started_at or now()
    if at > now() or at < component.created_at:
        raise HTTPException(422, 'Install date must be between the component start date and now')
    previous_installations = list(db.scalars(select(Installation).where(Installation.component_id == id)))
    if any(at < (i.ended_at or i.started_at) for i in previous_installations):
        raise HTTPException(409, 'Install date overlaps an existing installation')
    for previous in db.scalars(select(Installation).where(Installation.component_id == id, Installation.ended_at == None)):
        previous.ended_at = at
    installation = Installation(component_id=id, asset_id=asset_id, started_at=at)
    db.add(installation)
    db.flush()
    return installation


@app.post('/api/components/{id}/install', dependencies=[Depends(authenticated)])
def install(id: int, body: s.InstallInput, db: DBSession = Depends(session)):
    component = lock(db, Component, id)
    installation = record_installation(db, component, body.asset_id, body.started_at)
    return save(db, installation)


@app.put('/api/components/{id}', dependencies=[Depends(authenticated)])
def edit_component(id: int, body: s.ComponentInput, db: DBSession = Depends(session)):
    obj = lock(db, Component, id)
    if 'notes' not in body.model_fields_set:
        body.notes = obj.notes
    if obj.retired:
        raise HTTPException(409, 'Retired component history is read-only')
    if body.created_at > now():
        raise HTTPException(422, 'Component start date cannot be in the future')
    first = db.scalar(select(Installation).where(Installation.component_id == id).order_by(Installation.started_at))
    if body.in_use_since is None and first and body.created_at > first.started_at:
        raise HTTPException(422, 'In-use date cannot follow the first installation')
    parent_id, visited = body.parent_id, {id}
    while parent_id:
        if parent_id in visited:
            raise HTTPException(422, 'Component hierarchy cannot contain a cycle')
        visited.add(parent_id)
        parent = get(db, Component, parent_id)
        if parent.retired:
            raise HTTPException(409, 'A retired component cannot be a parent')
        parent_id = parent.parent_id
    active = db.scalar(select(Installation).where(Installation.component_id == id, Installation.ended_at == None))
    target_id = body.asset_id if 'asset_id' in body.model_fields_set else (active.asset_id if active else None)
    if body.parent_id and target_id is not None:
        parent_active = db.scalar(select(Installation).where(Installation.component_id == body.parent_id, Installation.ended_at == None))
        if not parent_active or target_id != parent_active.asset_id:
            raise HTTPException(409, 'Installed parent and child must share an asset')
    excluded = {'asset_id', 'installed_at', 'in_use_since'}
    if body.in_use_since is not None:
        excluded.add('created_at')
    for key, value in body.model_dump(exclude=excluded).items():
        setattr(obj, key, value)
    if body.in_use_since is not None:
        edit_in_use_since(db, obj, active, target_id, body.in_use_since, first)
        return save(db, obj)
    if 'asset_id' in body.model_fields_set:
        if target_id is None and active:
            end_installations(db, id)
        elif target_id is not None and (not active or active.asset_id != target_id):
            first_time = first is None
            record_installation(db, obj, target_id, body.installed_at or (body.created_at if first_time else None))
        elif active and body.installed_at and body.installed_at != active.started_at:
            raise HTTPException(422, 'Use Install / transfer to change installation history')
    return save(db, obj)


def edit_in_use_since(db, component, active, asset_id, at, first):
    if at > now():
        raise HTTPException(422, 'In-use date cannot be in the future')
    if asset_id is None:
        if active:
            end_installations(db, component.id)
        else:
            if first and at > first.started_at:
                raise HTTPException(422, 'In-use date cannot follow existing installation history')
            component.created_at = at
        return
    if not active or active.asset_id != asset_id:
        if not first:
            component.created_at = at
        record_installation(db, component, asset_id, at)
        return
    if at == active.started_at:
        return
    history = list(db.scalars(select(Installation).where(
        Installation.component_id == component.id, Installation.id != active.id)))
    if any(at < (item.ended_at or item.started_at) for item in history):
        raise HTTPException(409, 'In-use date overlaps a previous installation')
    if component.parent_id:
        parent = db.scalar(select(Installation).where(
            Installation.component_id == component.parent_id, Installation.ended_at == None))
        if not parent or parent.asset_id != asset_id or at < parent.started_at:
            raise HTTPException(409, 'In-use date cannot precede the parent installation')
    child_ids = select(Component.id).where(Component.parent_id == component.id)
    child_starts = db.scalars(select(Installation.started_at).where(
        Installation.component_id.in_(child_ids), Installation.asset_id == asset_id,
        Installation.started_at >= active.started_at))
    if any(start < at for start in child_starts):
        raise HTTPException(409, 'In-use date cannot follow an installed child component')
    active.started_at = at
    if not history:
        component.created_at = at


def end_installations(db, id, at=None):
    at = at or now()
    children = list(db.scalars(select(Component).where(Component.parent_id == id)))
    if any(db.scalar(select(Installation.id).where(Installation.component_id == c.id, Installation.ended_at == None)) for c in children):
        raise HTTPException(409, 'Remove child components first')
    for previous in db.scalars(select(Installation).where(Installation.component_id == id, Installation.ended_at == None)):
        previous.ended_at = at


@app.post('/api/components/{id}/remove', dependencies=[Depends(authenticated)])
def remove(id: int, db: DBSession = Depends(session)):
    lock(db, Component, id)
    end_installations(db, id)
    db.commit()
    return {'ok': True}


@app.post('/api/rules', dependencies=[Depends(authenticated)])
def add_rule(body: s.RuleInput, db: DBSession = Depends(session)):
    get(db, Component, body.component_id)
    if body.direction == 'lte' and body.metric != 'condition':
        raise HTTPException(422, 'Lower-bound rules require the condition metric')
    return save(db, Rule(**body.model_dump()))


@app.put('/api/rules/{id}', dependencies=[Depends(authenticated)])
def edit_rule(id: int, body: s.RuleInput, db: DBSession = Depends(session)):
    obj = get(db, Rule, id)
    if body.component_id != obj.component_id:
        raise HTTPException(422, 'Rule component cannot change')
    if body.direction == 'lte' and body.metric != 'condition':
        raise HTTPException(422, 'Lower-bound rules require the condition metric')
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    return save(db, obj)


@app.post('/api/inventory', dependencies=[Depends(authenticated)])
def add_inventory(body: s.InventoryInput, db: DBSession = Depends(session)):
    item = Inventory(**body.model_dump(exclude={'initial_quantity'}), quantity=0)
    db.add(item)
    db.flush()
    if body.initial_quantity:
        stock_move(db, item.id, body.initial_quantity, 0, 'Initial stock')
    return save(db, item)


def stock_move(db, id, delta, cost, note, occurred_at=None):
    item = lock(db, Inventory, id)
    if item.quantity + delta < 0:
        raise HTTPException(409, 'Insufficient stock')
    item.quantity += delta
    db.add(StockMove(inventory_id=id, delta=delta, cost=cost, note=note, created_at=occurred_at or now()))
    return item


@app.post('/api/inventory/{id}/adjust', dependencies=[Depends(authenticated)])
def adjust_stock(id: int, body: s.StockInput, db: DBSession = Depends(session)):
    item = stock_move(db, id, body.delta, body.cost, body.note)
    return save(db, item)


def care_timestamp(value, start):
    at = value or now()
    if at > now():
        raise HTTPException(422,'Performed at cannot be in the future')
    if at < start:
        raise HTTPException(422,'Performed at cannot precede In use since')
    return at


@app.put('/api/{scope}/{owner_id}/maintenance/{event_id}', dependencies=[Depends(authenticated)])
def edit_care(scope: str, owner_id: int, event_id: int, body: s.CareEdit, db: DBSession = Depends(session)):
    if scope == 'assets':
        owner = lock(db, Asset, owner_id)
        model, owner_column, start = AssetMaintenance, AssetMaintenance.asset_id, owner.in_use_since
    elif scope == 'components':
        owner = lock(db, Component, owner_id)
        model, owner_column, start = Maintenance, Maintenance.component_id, owner.created_at
    else:
        raise HTTPException(404, 'Unknown care history')
    event = db.scalar(select(model).where(model.id == event_id, owner_column == owner_id))
    if event is None:
        raise HTTPException(404, 'Care entry does not belong to this item')
    if event.action == 'remove' and body.cost:
        raise HTTPException(422, 'Removal cannot record a cost')
    if body.occurred_at and body.occurred_at != event.created_at:
        if scope == 'components' and event.action in ('replace', 'remove'):
            raise HTTPException(409, 'This date records a component lifecycle transition. Edit the title, notes or cost instead.')
        # Historical stock movements have no event foreign key. Even renamed
        # items must be protected when a care debit shares this timestamp.
        prefix = 'Asset care: ' if scope == 'assets' else 'Maintenance: '
        if event.action != 'inspect' and db.scalar(select(StockMove.id).where(
                StockMove.created_at == event.created_at, StockMove.delta < 0, StockMove.note.startswith(prefix))):
            raise HTTPException(409, 'A care stock movement shares this timestamp. Its date must be preserved.')
        at = care_timestamp(body.occurred_at, start)
        if scope == 'components' and owner.retired:
            retired_at = db.scalar(select(Maintenance.created_at).where(
                Maintenance.component_id == owner_id, Maintenance.action == 'replace').order_by(Maintenance.created_at))
            if retired_at and at > retired_at:
                raise HTTPException(422, 'Performed at cannot follow retirement')
        event.created_at = at
        db.flush()
        evaluate(db)
    event.title, event.note, event.cost = body.title, body.note, body.cost
    return save(db, event)


def validate_lifecycle_end(db, component, at):
    # Replacing in the current installation is safe to backdate. Earlier
    # transfers, removals or later care records must not silently be rewritten.
    for installation in db.scalars(select(Installation).where(Installation.component_id == component.id)):
        if at < (installation.ended_at or installation.started_at):
            raise HTTPException(409,'Performed at precedes later installation/removal history; choose a date after that history')
    if db.scalar(select(Maintenance.id).where(Maintenance.component_id == component.id,Maintenance.created_at > at)):
        raise HTTPException(409,'Component has care records after this date; replacement/removal would conflict with that history')
    child_ids = select(Component.id).where(Component.parent_id == component.id)
    if db.scalar(select(Installation.id).where(Installation.component_id.in_(child_ids),
        (Installation.ended_at == None) | (Installation.ended_at > at))):
        raise HTTPException(409,'Remove or replace child components before the chosen date')


@app.post('/api/components/{id}/maintenance', dependencies=[Depends(authenticated)])
def maintenance(id: int, body: s.MaintenanceInput, db: DBSession = Depends(session)):
    component = lock(db, Component, id)
    if body.action == 'inspect' and body.inventory_id is not None:
        raise HTTPException(422,'Inspections cannot consume inventory; use service or replacement when stock is used')
    if body.action == 'delete':
        if body.confirm_name != component.name:
            raise HTTPException(422, 'Type the component name exactly to confirm permanent deletion')
        if body.rule_id or body.inventory_id or body.cost:
            raise HTTPException(422, 'Deletion cannot consume stock, reset a rule or record a cost')
        if db.scalar(select(Component.id).where(Component.parent_id == id)):
            raise HTTPException(409, 'Detach or delete child components first, including retired children')
        mark_owner_pictures_deleted(db,'components',id)
        # Delete in dependency order on both SQLite and PostgreSQL. Asset usage
        # and stock movements belong to separate ledgers and remain untouched.
        for notification in db.scalars(select(Notification)):
            if notification.payload.get('component_id') == id:
                db.delete(notification)
        for model in (Maintenance, Installation, Rule):
            for item in db.scalars(select(model).where(model.component_id == id)):
                db.delete(item)
            db.flush()
        db.delete(component)
        db.commit()
        return {'deleted_id': id}
    if component.retired:
        raise HTTPException(409, 'Component is already retired')
    at = care_timestamp(body.occurred_at,component.created_at)
    if body.action in ('replace','remove'):
        validate_lifecycle_end(db,component,at)
    if body.action == 'remove':
        if body.rule_id or body.inventory_id or body.cost:
            raise HTTPException(422, 'Removal cannot consume stock, reset a rule or record a cost')
        end_installations(db, id,at)
    if body.rule_id:
        rule = get(db, Rule, body.rule_id)
        if rule.component_id != id or rule.action != body.action:
            raise HTTPException(422, 'Rule does not match this component and action')
    if body.action == 'service' and not body.rule_id and not body.title:
        raise HTTPException(422, 'Choose the service rule to reset')
    if body.inventory_id:
        stock_move(db, body.inventory_id, -body.quantity, 0, 'Maintenance: ' + component.name,at)
    event = Maintenance(component_id=id,title=body.title, rule_id=body.rule_id, action=body.action, note=body.note, cost=body.cost,created_at=at)
    db.add(event)
    db.flush()
    replacement_id = None
    if body.action == 'replace':
        if db.scalar(select(Component.id).where(Component.parent_id == id, Component.retired == False)):
            raise HTTPException(409, 'Replace or detach child components first')
        active = db.scalar(select(Installation).where(Installation.component_id == id, Installation.ended_at == None))
        component.retired = True
        fresh = Component(name=body.replacement_name or component.name, component_type=component.component_type, parent_id=component.parent_id,
                          profiles=component.profiles, offsets={}, created_at=event.created_at)
        db.add(fresh)
        db.flush()
        replacement_id = fresh.id
        if active:
            active.ended_at = event.created_at
            db.add(Installation(component_id=fresh.id, asset_id=active.asset_id, started_at=event.created_at))
        for old in list(db.scalars(select(Rule).where(Rule.component_id == id))):
            values = row(old)
            values.pop('id')
            values['component_id'] = fresh.id
            db.add(Rule(**values))
    db.commit()
    return {**row(event), 'replacement_id': replacement_id}


def ingest(body, db):
    asset = lock(db, Asset, body.asset_id)
    existing = db.scalar(select(Reading).where(Reading.asset_id == body.asset_id, Reading.source == body.source, Reading.external_id == body.external_id))
    if existing:
        if any(getattr(existing, k) != v for k, v in body.model_dump().items()):
            raise HTTPException(409, 'Reading ID already exists with different data')
        return row(existing)
    if asset.archived_at(body.occurred_at):
        raise HTTPException(409, 'Asset was archived at the reading time')
    if (body.metric == 'condition') != (body.mode == 'gauge'):
        raise HTTPException(422, 'Condition requires gauge mode; other metrics use counter or delta')
    if body.mode != 'gauge':
        other = db.scalar(select(Reading).where(Reading.asset_id == body.asset_id, Reading.metric == body.metric, Reading.mode != 'gauge').order_by(Reading.occurred_at.desc()))
        if other and (other.source != body.source or other.mode != body.mode):
            raise HTTPException(409, 'Use one source and mode per asset metric')
        if db.scalar(select(Activity.id).where(Activity.asset_id == body.asset_id, Activity.ignored == False)) and body.metric in ('km', 'hours', 'cycles'):
            raise HTTPException(409, 'Asset uses activity-derived usage; avoid double counting')
        if other and body.occurred_at <= other.occurred_at:
            raise HTTPException(409, 'Stale or out-of-order reading')
        if other and body.mode == 'counter' and body.value < other.value:
            raise HTTPException(409, 'Counter decreased; correct source before resuming')
    if datetime.fromisoformat(body.occurred_at) > datetime.now(timezone.utc):
        raise HTTPException(422, 'Future readings are not allowed')
    return save(db, Reading(**body.model_dump()))


@app.post('/api/readings', dependencies=[Depends(authenticated)])
def manual_reading(body: s.ReadingInput, db: DBSession = Depends(session)):
    return ingest(body, db)


@app.post('/api/metrics/ingest', dependencies=[Depends(ingest_authenticated)])
def ha_reading(body: s.ReadingInput, db: DBSession = Depends(session)):
    return ingest(body, db)


@app.post('/api/mappings', dependencies=[Depends(authenticated)])
def mapping(body: s.MappingInput, db: DBSession = Depends(session)):
    if body.asset_id is not None:
        get(db, Asset, body.asset_id).garmin_enabled = True
    obj = db.scalar(select(Mapping).where(Mapping.activity_type == body.activity_type, Mapping.profile == body.profile))
    if obj:
        obj.asset_id = body.asset_id
    else:
        obj = Mapping(**body.model_dump())
    db.add(obj)
    db.flush()
    try:
        updated = apply_mappings(db, body.activity_type, body.profile)
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    evaluate(db)
    db.commit()
    return {**row(obj), 'updated_activities':updated}


@app.post('/api/mappings/apply', dependencies=[Depends(authenticated)])
def remap_activities(db: DBSession = Depends(session)):
    try:
        updated = apply_mappings(db)
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    evaluate(db)
    db.commit()
    return {'updated_activities':updated}


@app.put('/api/activities/{id}', dependencies=[Depends(authenticated)])
def assign_activity(id: int, body: s.Assignment, db: DBSession = Depends(session)):
    obj = get(db, Activity, id)
    if body.asset_id:
        asset = lock(db, Asset, body.asset_id)
        if asset.archived_at(obj.occurred_at):
            raise HTTPException(409, 'Asset was archived at the activity time')
        asset.garmin_enabled = True
        if not body.ignored and db.scalar(select(Reading.id).where(Reading.asset_id == body.asset_id, Reading.mode != 'gauge', Reading.metric.in_(['km', 'hours', 'cycles']))):
            raise HTTPException(409, 'Asset already uses sensor usage')
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    obj.assigned = True
    return save(db, obj)


@app.post('/api/garmin/import', dependencies=[Depends(authenticated)])
def manual_import(rows: list[dict], db: DBSession = Depends(session)):
    if len(rows) > 10000:
        raise HTTPException(422, 'Maximum 10,000 activities per import')
    try:
        count = import_rows(db, rows)
    except ValueError as e:
        raise HTTPException(422, 'Invalid activity import: ' + str(e)[:200])
    evaluate(db)
    db.commit()
    return {'imported': count}


@app.post('/api/garmin/credentials', dependencies=[Depends(authenticated)])
def authenticate_garmin(body: s.GarminCredentialsInput, db: DBSession = Depends(session)):
    supplied = body.api_key.get_secret_value().strip() if body.api_key else None
    try:
        key = supplied if supplied is not None else garmin_key(db)
        client.access_token(key, force=True)
    except (GarminError, ValueError) as error:
        if supplied is None:
            credential = db.get(IntegrationCredential, 'garmin')
            if credential:
                credential.last_error = str(error)[:200]
                db.commit()
        raise HTTPException(502, str(error)) from None
    credential = db.get(IntegrationCredential, 'garmin') or IntegrationCredential(name='garmin')
    if supplied is not None:
        credential.encrypted_value = cipher().encrypt(key.encode()).decode()
    credential.fingerprint = fingerprint(key)
    credential.verified_at = now()
    credential.last_error = ''
    db.add(credential)
    db.commit()
    return garmin_status(db)


@app.delete('/api/garmin/credentials', dependencies=[Depends(authenticated)])
def remove_garmin_credentials(db: DBSession = Depends(session)):
    credential = db.get(IntegrationCredential, 'garmin')
    if credential:
        db.delete(credential)
        db.commit()
    return garmin_status(db)


@app.post('/api/garmin/sync', dependencies=[Depends(authenticated)])
def sync(start_date: date, end_date: date, db: DBSession = Depends(session)):
    return sync_range(db,start_date,end_date)


def sync_range(db, start_date, end_date):
    if start_date > end_date:
        raise HTTPException(422, 'Start date must precede end date')
    try:
        count = reconcile(db, client.fetch(start_date.isoformat(), end_date.isoformat(), api_key=garmin_key(db)), start_date.isoformat(), end_date.isoformat())
    except GarminError as e:
        raise HTTPException(502, str(e))
    except Exception:
        # Do not expose upstream response bodies, keys or transport URLs.
        raise HTTPException(502, 'Garmin import failed validation or connection; check configuration')
    state = db.get(JobState, 'garmin') or JobState(name='garmin')
    state.last_success, state.last_error = now(), ''
    db.add(state)
    evaluate(db)
    db.commit()
    return {'imported': count, 'sync_report':{**import_coverage(db), 'start_date':start_date.isoformat(),
                                            'end_date':end_date.isoformat(), 'imported':count}}


@app.post('/api/assets/{id}/garmin/sync', dependencies=[Depends(authenticated)])
def sync_asset_history(id: int, db: DBSession = Depends(session)):
    asset = get(db,Asset,id)
    if not asset.garmin_enabled:
        raise HTTPException(422, 'Enable Garmin activity import for this asset before syncing')
    try:
        zone = ZoneInfo(os.getenv('TZ','Asia/Kuala_Lumpur'))
    except ZoneInfoNotFoundError:
        raise HTTPException(422,'Set a valid application timezone before syncing') from None
    start = datetime.fromisoformat(asset.in_use_since).astimezone(zone).date()
    end = datetime.now(zone).date()
    return sync_range(db,start,end)


@app.post('/api/notifications/evaluate', dependencies=[Depends(authenticated)])
def evaluate_rules(db: DBSession = Depends(session)):
    evaluate(db)
    db.commit()
    return {'ok': True}


@app.post('/api/notifications/{id}/retry', dependencies=[Depends(authenticated)])
def retry(id: int, db: DBSession = Depends(session)):
    obj = get(db, Notification, id)
    if obj.status == 'suppressed':
        raise HTTPException(409, 'This reminder was suppressed at archival')
    obj.status, obj.next_at, obj.attempts = 'pending', now(), 0
    return save(db, obj)


@app.get('/api/export', dependencies=[Depends(authenticated)])
def export(db: DBSession = Depends(session)):
    return {'format': 1, 'exported_at': now(), 'tables': {m.__tablename__: [row(x) for x in db.scalars(select(m))] for m in TABLES}}
