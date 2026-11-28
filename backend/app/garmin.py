"""Only the official Personal API host and documented paths are used."""
import os
import time
import hashlib
import threading
import base64
import json
import math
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
        self.key_fingerprint = None
        self.token_lock = threading.RLock()

    def access_token(self, api_key=None, force=False):
        with self.token_lock:
            return self._access_token(api_key, force)

    def _access_token(self, api_key, force):
        key = (api_key if api_key is not None else secret('GARMIN_API_KEY')).strip()
        fingerprint = hashlib.sha256(key.encode()).hexdigest()
        if not force and self.token and self.key_fingerprint == fingerprint and time.monotonic() < self.expires:
            return self.token
        if not key:
            raise GarminError('GARMIN_API_KEY is not configured')
        try:
            response = self.client.post(TOKEN_PATH, headers={'Authorization': 'ApiKey ' + key, 'Accept': '*/*'})
        except httpx.HTTPError:
            raise GarminError('Could not reach Garmin; check network access and try again') from None
        if response.status_code != 200:
            raise GarminError(f'Garmin token request failed (HTTP {response.status_code}); check key and expiry')
        token = response.text.strip()
        try:
            parts = token.split('.')
            if len(parts) != 3 or not all(parts) or not token.isascii() or any(c.isspace() for c in token):
                raise ValueError('Invalid token format')
            payload = base64.b64decode(parts[1] + '=' * (-len(parts[1]) % 4), altchars=b'-_', validate=True)
            expiration = json.loads(payload)['exp']
            if isinstance(expiration, bool) or not isinstance(expiration, (float, int)) or not math.isfinite(expiration):
                raise ValueError('Invalid expiration')
            lifetime = min(expiration - time.time(), 86400)
        except (ValueError, KeyError, TypeError, OverflowError):
            raise GarminError('Garmin did not return a valid plain-text access token') from None
        if lifetime <= 0:
            raise GarminError('Garmin returned an expired token; check the server clock and API key')
        # The token comes directly from Garmin over HTTPS. The unverified exp
        # claim is used only to schedule renewal, never as a local login proof.
        self.token = token
        self.key_fingerprint = fingerprint
        self.expires = time.monotonic() + max(0, lifetime - min(300, lifetime / 10))
        return self.token

    def fetch(self, start_date, end_date, api_key=None):
        rows = []
        for page in range(1000):
            params = dict(start=page * 99, limit=99, startDate=start_date, endDate=end_date,
                          sortOrder='asc', excludeChildren='true')
            response = self.client.get(ACTIVITIES_PATH, params=params,
                                       headers={'Authorization': 'Bearer ' + self.access_token(api_key)})
            if response.status_code == 401:
                response = self.client.get(ACTIVITIES_PATH, params=params,
                                           headers={'Authorization': 'Bearer ' + self.access_token(api_key, force=True)})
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
