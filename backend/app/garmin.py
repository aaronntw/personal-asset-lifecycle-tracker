"""Only the official Personal API host and documented paths are used."""
import os
import time
from datetime import datetime, timezone
import httpx
from pydantic import ValidationError
from sqlalchemy import select
from .config import secret
from .models import Activity, Mapping, Reading
from .schemas import GarminRow

HOST = 'https://personal.connectapi.garmin.com'
TOKEN_PATH = '/personalapitoken-service/personal-api/personal-api-key/token'
ACTIVITIES_PATH = '/activitylist-service/activities/search/activities'


class GarminError(Exception):
    pass


class GarminClient:
    def __init__(self, transport=None):
        self.client = httpx.Client(base_url=HOST, timeout=30, follow_redirects=False, transport=transport)
        self.token = None
        self.expires = 0

    def access_token(self):
        if self.token and time.monotonic() < self.expires:
            return self.token
        key = secret('GARMIN_API_KEY')
        if not key:
            raise GarminError('GARMIN_API_KEY is not configured')
        response = self.client.post(TOKEN_PATH, headers={'Authorization': 'ApiKey ' + key})
        if response.status_code != 200:
            raise GarminError(f'Garmin token request failed (HTTP {response.status_code}); check key and expiry')
        body = response.json()
        self.token = body.get('access_token')
        if not isinstance(self.token, str) or not self.token:
            raise GarminError('Garmin token response has no access_token; verify official token response schema')
        self.expires = time.monotonic() + min(float(body.get('expires_in', 86400)), 86400) - 300
        return self.token

    def fetch(self, start_date, end_date):
        rows = []
        for page in range(1000):
            params = dict(start=page * 99, limit=99, startDate=start_date, endDate=end_date,
                          sortOrder='asc', excludeChildren='true')
            response = self.client.get(ACTIVITIES_PATH, params=params,
                                       headers={'Authorization': 'Bearer ' + self.access_token()})
            if response.status_code == 401:
                self.token = None
                response = self.client.get(ACTIVITIES_PATH, params=params,
                                           headers={'Authorization': 'Bearer ' + self.access_token()})
            if response.status_code != 200:
                raise GarminError(f'Garmin activities request failed (HTTP {response.status_code}); retry later')
            batch = response.json()
            if not isinstance(batch, list):
                raise GarminError('Unexpected Garmin activity response')
            rows.extend(batch)
            if len(batch) < 99:
                return rows
        raise GarminError('Import exceeded 99,000 activities; use smaller date windows')


def import_rows(db, rows):
    # Validate the whole batch before mutating. Reimports update by immutable external ID.
    parsed = [GarminRow.model_validate(row) for row in rows]
    for row in parsed:
        kind = row.activityType.get('typeKey')
        if not isinstance(kind, str) or not kind or len(kind) > 100:
            raise ValueError('activityType.typeKey is required')
        at = datetime.strptime(row.startTimeGMT, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc).isoformat()
        activity = db.scalar(select(Activity).where(Activity.external_id == str(row.activityId)))
        if not activity:
            activity = Activity(external_id=str(row.activityId), assigned=False, ignored=False)
        profile = 'indoor' if any(word in kind for word in ('indoor', 'virtual', 'treadmill')) else 'outdoor'
        if not activity.assigned:
            mapping = db.scalar(select(Mapping).where(Mapping.activity_type == kind, Mapping.profile == profile))
            activity.asset_id = mapping.asset_id if mapping else None
            activity.profile = profile
        if activity.asset_id and db.scalar(select(Reading.id).where(Reading.asset_id == activity.asset_id, Reading.metric.in_(['km', 'hours', 'cycles']), Reading.mode != 'gauge')):
            raise ValueError('Mapped asset already uses sensor usage; use a separate asset to prevent double counting')
        activity.name = row.activityName
        activity.activity_type = kind
        activity.occurred_at = at
        activity.local_date = datetime.strptime(row.startTimeLocal, '%Y-%m-%d %H:%M:%S').date().isoformat() if row.startTimeLocal else None
        activity.missing = False
        activity.distance = row.distance / 1000
        activity.hours = (row.movingDuration if row.movingDuration is not None else row.duration) / 3600
        db.add(activity)
        db.flush()
    db.flush()
    return len(parsed)


def reconcile(db, rows, start_date, end_date):
    count = import_rows(db, rows)
    seen = {str(r['activityId']) for r in rows}
    # Only a fully fetched, unfiltered date window may mark upstream deletions.
    # Garmin filters use local dates; never compare these boundaries with UTC dates.
    for activity in db.scalars(select(Activity).where(Activity.local_date >= start_date, Activity.local_date <= end_date)):
        activity.missing = activity.external_id not in seen
    return count


client = GarminClient()
