import os
from pathlib import Path
from sqlalchemy import URL
from dotenv import load_dotenv

# Local development: load the repository .env without overriding container variables.
# Docker deployments still need to pass/mount configuration explicitly.
load_dotenv(Path(__file__).resolve().parents[2] / '.env', override=False)


def secret(name, default=''):
    path = os.getenv(name + '_FILE')
    return Path(path).read_text().strip() if path else os.getenv(name, default)


def database_url():
    if os.getenv('DATABASE_URL'):
        return os.environ['DATABASE_URL']
    if os.getenv('DB_TYPE', 'sqlite') == 'postgres':
        return URL.create('postgresql+psycopg', username=os.environ['POSTGRES_USER'],
                          password=secret('POSTGRES_PASSWORD'), host=os.environ['POSTGRES_HOST'],
                          port=int(os.getenv('POSTGRES_PORT', '5432')), database=os.environ['POSTGRES_DB'],
                          query={'sslmode': os.getenv('POSTGRES_SSLMODE', 'prefer')})
    path = Path(os.getenv('SQLITE_PATH', './data/lifecycle.db'))
    path.parent.mkdir(parents=True, exist_ok=True)
    return 'sqlite:///' + str(path)


SECRET = secret('APP_SECRET_KEY')
USERNAME = os.getenv('WEB_AUTH_USERNAME', 'admin')
PASSWORD = secret('WEB_AUTH_PASSWORD')
INGEST_TOKEN = secret('HA_INGEST_TOKEN')
SECURE_COOKIE = os.getenv('COOKIE_SECURE', 'true').lower() == 'true'
