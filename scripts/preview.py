"""Local development only. Uses an isolated database and explicit preview account."""
import os
import secrets
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0, str(root))
os.environ.setdefault('APP_SECRET_KEY', secrets.token_urlsafe(48))
os.environ.setdefault('WEB_AUTH_USERNAME', 'preview')
os.environ.setdefault('WEB_AUTH_PASSWORD', 'preview-only-password')
os.environ.setdefault('COOKIE_SECURE', 'false')
os.environ.setdefault('SCHEDULER_ENABLED', 'false')
os.environ.setdefault('SQLITE_PATH', './data/preview.db')
from alembic.config import Config
from alembic import command
command.upgrade(Config('backend/alembic.ini'), 'head')
import uvicorn
uvicorn.run('backend.app.main:app', host='127.0.0.1', port=8000)
