import os
import tempfile
from pathlib import Path
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

os.environ['DATABASE_URL'] = os.getenv('TEST_DATABASE_URL', 'sqlite:///' + str(Path(tempfile.mkdtemp()) / 'test.db'))
os.environ['APP_SECRET_KEY'] = 'test-only-session-signing-secret-at-least-32'
os.environ['WEB_AUTH_PASSWORD'] = 'test-only-password'
os.environ['COOKIE_SECURE'] = 'false'
os.environ['SCHEDULER_ENABLED'] = 'false'
os.environ['HA_INGEST_TOKEN'] = 'test-only-ingest-token'

from backend.app.database import engine, Base
from backend.app.main import app
from backend.app.security import attempts


@pytest.fixture
def client(monkeypatch):
    # Never use an operator's real integration key in automated tests.
    monkeypatch.delenv('GARMIN_API_KEY', raising=False)
    monkeypatch.delenv('GARMIN_API_KEY_FILE', raising=False)
    for name in ('S3_ACCESS_KEY_ID','S3_SECRET_ACCESS_KEY','S3_SESSION_TOKEN','S3_BUCKET','S3_ENDPOINT_URL'):
        monkeypatch.delenv(name,raising=False)
        monkeypatch.delenv(name+'_FILE',raising=False)
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql('DROP TABLE IF EXISTS alembic_version')
    command.upgrade(Config('backend/alembic.ini'), 'head')
    attempts.clear()
    with TestClient(app, headers={'X-Requested-With': 'AssetTracker'}) as client:
        assert client.post('/api/auth/login', json={'username':'admin','password':'test-only-password'}).status_code == 200
        yield client
