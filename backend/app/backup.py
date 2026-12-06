"""Offline portable restore, to an empty migrated database only."""
import json
import sys
from sqlalchemy import select, text
from .database import Session, engine
from .models import TABLES


def restore(path):
    payload = json.load(open(path, encoding='utf-8'))
    optional_tables = {'asset_rules','asset_maintenance','device_states','pictures'}
    fields_present = set(payload.get('tables',{}))
    expected = {m.__tablename__ for m in TABLES}
    if payload.get('format') != 1 or fields_present - expected or expected-fields_present-optional_tables:
        raise ValueError('Unsupported backup format')
    for name in optional_tables:
        payload['tables'].setdefault(name,[])
    with Session.begin() as db:
        if any(db.scalar(select(m).limit(1)) for m in TABLES):
            raise ValueError('Target database must be empty')
        for model in TABLES:
            values = payload['tables'][model.__tablename__]
            if model.__tablename__ == 'assets':
                for value in values:
                    value.setdefault('in_use_since', value.get('created_at'))
                    value.setdefault('time_basis', 'timer')
                    value.setdefault('garmin_enabled', any(x.get('asset_id') == value['id'] for table in ('mappings', 'activities') for x in payload['tables'][table]))
                    value.setdefault('tracked_metrics', ['km', 'hours', 'cycles'])
                    for name in ('location','model','battery_type','ha_battery_entity','ha_availability_entity'):
                        value.setdefault(name,'')
                    value.setdefault('template','custom')
                    value.setdefault('archive_periods', [])
                    for name in ('purchase_date', 'warranty_expiry', 'purchase_price',
                                 'disposal_date', 'disposal_method', 'disposal_proceeds'):
                        value.setdefault(name, None)
            if model.__tablename__ in ('maintenance', 'asset_maintenance'):
                for value in values:
                    value.setdefault('title', '')
            if model.__tablename__ == 'activities':
                for value in values:
                    for name in ('duration_seconds', 'moving_seconds', 'elapsed_seconds'):
                        value.setdefault(name, None)
            if model.__tablename__ == 'components':
                for value in values:
                    value.setdefault('component_type', '')
                    value.setdefault('notes', '')
            fields = {c.name for c in model.__table__.columns}
            if any(set(value) != fields for value in values):
                raise ValueError('Invalid backup columns')
            # Parent components must precede children. Normal exports preserve creation order.
            if model.__tablename__ == 'components':
                ordered, pending, seen = [], list(values), set()
                while pending:
                    batch = [v for v in pending if v['parent_id'] is None or v['parent_id'] in seen]
                    if not batch:
                        raise ValueError('Invalid component hierarchy')
                    for value in batch:
                        ordered.append(value)
                        pending.remove(value)
                        seen.add(value['id'])
                values = ordered
            for value in values:
                db.add(model(**value))
                db.flush()
            if engine.dialect.name == 'postgresql' and 'id' in fields and values:
                table = model.__tablename__  # Fixed internal table names only.
                db.execute(text(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), (SELECT MAX(id) FROM {table}))"))


if __name__ == '__main__':
    restore(sys.argv[1])
    print('Restore completed')
