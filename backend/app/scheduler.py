import os
from datetime import datetime, timezone, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from .database import Session
from .models import JobState, now
from .garmin import client, reconcile
from .notifications import evaluate, deliver
from .config import secret
from .credentials import garmin_key
from .pictures import cleanup_pictures


def tick():
    with Session() as db:
        cleanup_pictures(db)
        state = db.get(JobState, 'garmin')
        if not state:
            state = JobState(name='garmin')
            db.add(state)
            db.commit()
        interval = max(5, int(os.getenv('GARMIN_SYNC_INTERVAL_MINUTES', '360')))
        due = not state.last_success or datetime.now(timezone.utc) - datetime.fromisoformat(state.last_success) >= timedelta(minutes=interval)
        if due:
            try:
                key = garmin_key(db)
                if not key:
                    evaluate(db)
                    db.commit()
                    deliver(db)
                    return
                end = datetime.now(timezone.utc).date()
                rows = client.fetch((end - timedelta(days=14)).isoformat(), end.isoformat(), api_key=key)
                reconcile(db, rows, (end - timedelta(days=14)).isoformat(), end.isoformat())
                state.last_success = now()
                state.last_error = ''
                db.commit()
            except Exception:
                db.rollback()
                state = db.get(JobState, 'garmin')
                state.last_error = 'Garmin sync failed; inspect credentials or run a manual import'
                db.commit()
        evaluate(db)
        db.commit()
        deliver(db)


def start():
    scheduler = BackgroundScheduler(timezone='UTC')
    scheduler.add_job(tick, 'interval', minutes=5, id='lifecycle', max_instances=1, coalesce=True)
    scheduler.start()
    return scheduler
