from datetime import datetime, timezone
from sqlalchemy import select
from .models import Asset, Activity, Reading, Component, Installation, Rule, Maintenance, now


def dt(value):
    return datetime.fromisoformat(value)


def usage_events(db, asset_id):
    """Canonical usage ledger. Activity corrections/reassignments are reflected on every read."""
    events = []
    for a in db.scalars(select(Activity).where(Activity.asset_id == asset_id, Activity.ignored == False, Activity.missing == False)):
        for metric, value in [('km', a.distance), ('hours', a.hours), ('cycles', 1)]:
            events.append((a.occurred_at, a.profile, metric, value))
    counters = {}
    for r in db.scalars(select(Reading).where(Reading.asset_id == asset_id).order_by(Reading.occurred_at, Reading.id)):
        if r.mode == 'gauge':
            continue
        delta = r.value
        if r.mode == 'counter':
            key = (r.source, r.metric)
            # First counter is a baseline; initialise asset offsets for prior mileage.
            delta = r.value - counters.get(key, r.value)
            counters[key] = r.value
        events.append((r.occurred_at, r.profile, r.metric, delta))
    return events


def asset_metrics(db, asset):
    result = dict(asset.offsets)
    for _, _, metric, value in usage_events(db, asset.id):
        result[metric] = result.get(metric, 0) + value
    return result


def component_metrics(db, component, until=None):
    until = until or now()
    result = dict(component.offsets)
    for install in db.scalars(select(Installation).where(Installation.component_id == component.id)):
        end = min(install.ended_at or until, until)
        for at, profile, metric, value in usage_events(db, install.asset_id):
            if install.started_at <= at < end and profile in component.profiles:
                result[metric] = result.get(metric, 0) + value
    result['days'] = max(0, (dt(until) - dt(component.created_at)).total_seconds() / 86400)
    return result


def rule_status(db, rule):
    component = db.get(Component, rule.component_id)
    current = component_metrics(db, component)
    maintenance = db.scalar(select(Maintenance).where(
        Maintenance.component_id == component.id, Maintenance.rule_id == rule.id,
        Maintenance.action == 'service').order_by(Maintenance.created_at.desc()))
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
    if not rule.enabled or component.retired:
        state = 'inactive'
    return dict(id=rule.id, component_id=component.id, component=component.name, name=rule.name,
                action=rule.action, metric=rule.metric, value=round(value, 3), threshold=rule.threshold,
                progress=round(progress, 2), state=state, baseline=maintenance.id if maintenance else 0)
