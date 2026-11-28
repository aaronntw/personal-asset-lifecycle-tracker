import secrets
import time
from collections import defaultdict
from urllib.parse import urlsplit
from fastapi import Request, HTTPException
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from . import config

attempts = defaultdict(list)


def signer():
    return URLSafeTimedSerializer(config.SECRET, salt='asset-session-v1')


def check_origin(request):
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        if request.headers.get('x-requested-with') != 'AssetTracker':
            raise HTTPException(403, 'Missing request verification header')
        origin = request.headers.get('origin')
        # Reverse proxy must preserve Host. No forwarded host is trusted here.
        if origin and urlsplit(origin).netloc != request.headers.get('host'):
            raise HTTPException(403, 'Cross-origin request rejected')


def authenticated(request: Request):
    check_origin(request)
    try:
        user = signer().loads(request.cookies.get('session', ''), max_age=43200)
        if user != config.USERNAME:
            raise BadSignature('user changed')
    except (BadSignature, SignatureExpired):
        raise HTTPException(401, 'Sign in required')


def login_allowed(request, username, password):
    key = request.client.host if request.client else 'unknown'
    recent = [t for t in attempts[key] if time.monotonic() - t < 900]
    attempts[key] = recent
    if len(recent) >= 10:
        raise HTTPException(429, 'Too many sign-in attempts; try in 15 minutes')
    ok = secrets.compare_digest(username.encode(), config.USERNAME.encode()) & secrets.compare_digest(password.encode(), config.PASSWORD.encode())
    if not ok:
        recent.append(time.monotonic())
        raise HTTPException(401, 'Invalid username or password')
    attempts.pop(key, None)


def ingest_authenticated(request: Request):
    token = request.headers.get('authorization', '')
    if not config.INGEST_TOKEN or not secrets.compare_digest(token.encode(), ('Bearer ' + config.INGEST_TOKEN).encode()):
        raise HTTPException(401, 'Invalid ingestion token')
