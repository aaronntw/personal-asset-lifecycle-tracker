import os
from datetime import datetime, timedelta, timezone
import httpx
from sqlalchemy import select
from .config import secret
from .models import Rule, AssetRule, Inventory, Notification, now
from .lifecycle import rule_status, asset_rule_status


def evaluate(db):
    keys = set(db.scalars(select(Notification.key)))
    for rule in db.scalars(select(Rule)):
        state = rule_status(db, rule)
        if state['state'] not in ('overdue', 'due soon'):
            continue
        key = f"rule:{rule.id}:{state['baseline']}:{state['state']}"
        if key not in keys:
            db.add(Notification(key=key, payload={'event': 'maintenance_due', **state}))
            keys.add(key)
    for rule in db.scalars(select(AssetRule)):
        state = asset_rule_status(db,rule)
        key = f"asset-rule:{rule.id}:{state['baseline']}:{state['state']}"
        if state['state'] in ('overdue','due soon') and key not in keys:
            db.add(Notification(key=key,payload={'event':'maintenance_due',**state}))
            keys.add(key)
    for item in db.scalars(select(Inventory)):
        # One low-stock event per UTC day, deduplicated across retries/restarts.
        key = f'stock:{item.id}:{now()[:10]}'
        if item.quantity <= item.minimum and key not in keys:
            db.add(Notification(key=key, payload={'event': 'low_stock', 'item': item.name, 'quantity': item.quantity, 'unit': item.unit}))
    db.flush()


def deliver(db, transport=None):
    url = secret('HA_NOTIFICATION_WEBHOOK_URL')
    if not url:
        return
    # Destination is operator-controlled environment configuration, never arbitrary request input.
    with httpx.Client(timeout=15, follow_redirects=False, transport=transport) as http:
        for item in db.scalars(select(Notification).where(Notification.status == 'pending', Notification.next_at <= now()).limit(50)):
            item.attempts += 1
            try:
                response = http.post(url, json={'notification_id': item.id, **item.payload})
                response.raise_for_status()
                item.status = 'accepted'
                item.last_error = ''
            except httpx.HTTPError:
                item.last_error = 'Home Assistant did not accept the webhook'
                item.next_at = (datetime.now(timezone.utc) + timedelta(seconds=min(86400, 60 * 2 ** min(item.attempts, 10)))).isoformat()
                if item.attempts >= 12:
                    item.status = 'failed'
            db.commit()
