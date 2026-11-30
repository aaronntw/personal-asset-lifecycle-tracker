from datetime import datetime, timezone
from sqlalchemy import select
from .models import Asset, Activity, Reading, Component, Installation, Rule, Maintenance, AssetMaintenance, DeviceState, now


def dt(value):
    return datetime.fromisoformat(value)


def activity_hours(activity, basis='timer'):
    fields = {'timer':'duration_seconds', 'moving':'moving_seconds', 'elapsed':'elapsed_seconds'}
    seconds = getattr(activity, fields[basis])
    if seconds is None:
        seconds = activity.duration_seconds if activity.duration_seconds is not None else activity.moving_seconds
    return seconds / 3600 if seconds is not None else activity.hours


def garmin_totals(db, asset):
    rows = list(db.scalars(select(Activity).where(Activity.asset_id == asset.id)))
    active = [a for a in rows if not a.ignored and not a.missing]
    return {'activities':len(active), 'km':sum(a.distance for a in active),
            'hours':sum(activity_hours(a,asset.time_basis) for a in active),
            'timer_hours':sum(a.duration_seconds or 0 for a in active)/3600,
            'moving_hours':sum(a.moving_seconds or 0 for a in active)/3600,
            'elapsed_hours':sum(a.elapsed_seconds or 0 for a in active)/3600,
            'time_basis':asset.time_basis,
            'fallback_durations':sum(getattr(a, {'timer':'duration_seconds','moving':'moving_seconds','elapsed':'elapsed_seconds'}[asset.time_basis]) is None for a in active),
            'ignored':sum(bool(a.ignored) for a in rows), 'missing':sum(bool(a.missing) for a in rows),
            'first_activity':min((a.occurred_at for a in active),default=None),
            'last_activity':max((a.occurred_at for a in active),default=None)}


def usage_events(db, asset_id):
    """Canonical usage ledger. Activity corrections/reassignments are reflected on every read."""
    events = []
    asset = db.get(Asset, asset_id)
    for a in db.scalars(select(Activity).where(Activity.asset_id == asset_id, Activity.ignored == False, Activity.missing == False)):
        for metric, value in [('km', a.distance), ('hours', activity_hours(a, asset.time_basis)), ('cycles', 1)]:
            events.append((a.occurred_at, a.profile, metric, value))
    counters = {}
    for r in db.scalars(select(Reading).where(Reading.asset_id == asset_id).order_by(Reading.occurred_at, Reading.id)):
        if r.mode == 'gauge':
            continue
        delta = r.value
        if r.mode == 'counter':
            key = (r.source, r.metric, sum(1 for p in asset.archive_periods if p["end"] and p["end"] <= r.occurred_at))
            # First counter is a baseline; initialise asset offsets for prior mileage.
            delta = r.value - counters.get(key, r.value)
            counters[key] = r.value
        events.append((r.occurred_at, r.profile, r.metric, delta))
    return events


def asset_metrics(db, asset, until=None):
    until = until or now()
    result = dict(asset.offsets)
    for at, _, metric, value in usage_events(db, asset.id):
        if dt(at) < dt(until):
            result[metric] = result.get(metric, 0) + value
    result['days'] = max(0, (dt(until) - dt(asset.in_use_since)).total_seconds()/86400)
    return result


def device_status(db, asset):
    battery = None
    availability = None
    seen = []
    reading = db.scalar(select(Reading).where(Reading.asset_id == asset.id, Reading.metric == 'condition', Reading.mode == 'gauge').order_by(Reading.occurred_at.desc()))
    if reading:
        battery = {'value':reading.value, 'occurred_at':reading.occurred_at}
    for item in db.scalars(select(DeviceState).where(DeviceState.asset_id == asset.id)):
        expected = asset.ha_battery_entity if item.kind == 'battery' else asset.ha_availability_entity
        if item.entity_id != expected:
            continue
        if item.last_seen:
            seen.append(item.last_seen)
        if item.kind == 'battery' and (not battery or item.occurred_at >= battery['occurred_at']):
            battery = {'value':None if item.state in ('unknown','unavailable') else float(item.state), 'occurred_at':item.occurred_at}
        elif item.kind == 'availability':
            availability = {'state':item.state, 'occurred_at':item.occurred_at}
    for item in (battery,availability):
        if item:
            item['stale'] = (dt(now())-dt(item['occurred_at'])).total_seconds() > 172800
    return {'battery':battery,'availability':availability,'last_seen':max(seen,default=None)}


def asset_rule_status(db, rule):
    asset = db.get(Asset,rule.asset_id)
    current = asset_metrics(db,asset)
    maintenance = db.scalar(select(AssetMaintenance).where(AssetMaintenance.rule_id == rule.id,
        AssetMaintenance.action.in_(['service','replace'])).order_by(AssetMaintenance.created_at.desc(),AssetMaintenance.id.desc()))
    baseline = asset_metrics(db,asset,maintenance.created_at) if maintenance else {}
    value = current.get(rule.metric,0)-baseline.get(rule.metric,0)
    stale = False
    if rule.metric == 'condition':
        battery = device_status(db,asset)['battery']
        value = battery['value'] if battery and battery['value'] is not None else 0
        stale = not battery or battery['stale'] or battery['value'] is None
    if rule.direction == 'lte':
        due = value <= rule.threshold
        warning = value <= rule.threshold*(2-rule.warning_percent/100)
        progress = rule.threshold/value*100 if value else 100
    else:
        due = value >= rule.threshold
        warning = value >= rule.threshold*rule.warning_percent/100
        progress = value/rule.threshold*100
    state = 'unknown' if stale else 'overdue' if due else 'due soon' if warning else 'healthy'
    if not rule.enabled or asset.archived:
        state = 'inactive'
    return dict(id=rule.id, scope='asset', asset_id=asset.id, component_id=None, component=asset.name,
        name=rule.name,action=rule.action,metric=rule.metric,value=round(value,3),threshold=rule.threshold,
        progress=round(progress,2),state=state,baseline=maintenance.id if maintenance else 0)


def component_metrics(db, component, until=None):
    until = until or now()
    if component.retired:
        replaced = db.scalar(select(Maintenance.created_at).where(Maintenance.component_id == component.id,
            Maintenance.action == 'replace').order_by(Maintenance.created_at))
        if replaced:
            until = min(until,replaced)
    result = dict(component.offsets)
    for install in db.scalars(select(Installation).where(Installation.component_id == component.id)):
        end = min(install.ended_at or until, until)
        for at, profile, metric, value in usage_events(db, install.asset_id):
            if dt(install.started_at) <= dt(at) < dt(end) and profile in component.profiles:
                result[metric] = result.get(metric, 0) + value
    result['days'] = max(0, (dt(until) - dt(component.created_at)).total_seconds() / 86400)
    return result


def rule_status(db, rule):
    component = db.get(Component, rule.component_id)
    current = component_metrics(db, component)
    maintenance = db.scalar(select(Maintenance).where(
        Maintenance.component_id == component.id, Maintenance.rule_id == rule.id,
        Maintenance.action == 'service').order_by(Maintenance.created_at.desc(),Maintenance.id.desc()))
    baseline = component_metrics(db, component, maintenance.created_at) if maintenance else {}
    value = current.get(rule.metric, 0) - baseline.get(rule.metric, 0)
    stale = False
    if rule.metric == 'condition':
        active = db.scalar(select(Installation).where(Installation.component_id == component.id, Installation.ended_at == None))
        reading = db.scalar(select(Reading).where(Reading.asset_id == active.asset_id, Reading.metric == 'condition', Reading.mode == 'gauge').order_by(Reading.occurred_at.desc())) if active else None
        value = reading.value if reading else 0
        stale = not reading or (dt(now()) - dt(reading.occurred_at)).total_seconds() > 86400 * 2
    if rule.direction == 'lte':
        due = value <= rule.threshold
        warning = value <= rule.threshold * (2 - rule.warning_percent / 100)
        progress = rule.threshold / value * 100 if value else 100
    else:
        due = value >= rule.threshold
        warning = value >= rule.threshold * rule.warning_percent / 100
        progress = value / rule.threshold * 100
    state = 'unknown' if stale else 'overdue' if due else 'due soon' if warning else 'healthy'
    owner = db.scalar(select(Asset).join(Installation, Installation.asset_id == Asset.id).where(
        Installation.component_id == component.id, Installation.ended_at == None))
    if not rule.enabled or component.retired or (owner and owner.archived):
        state = 'inactive'
    return dict(id=rule.id, component_id=component.id, component=component.name, name=rule.name,
                action=rule.action, metric=rule.metric, value=round(value, 3), threshold=rule.threshold,
                progress=round(progress, 2), state=state, baseline=maintenance.id if maintenance else 0)
