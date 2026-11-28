#!/bin/sh
set -eu
mkdir -p /data
python -m alembic -c backend/alembic.ini upgrade head
# One worker owns the scheduler. Do not add Uvicorn workers or replicas.
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers &
API_PID=$!
nginx -g 'daemon off;' &
WEB_PID=$!
cleanup() { kill "$API_PID" "$WEB_PID" 2>/dev/null || true; }
trap cleanup EXIT
trap 'exit 0' TERM INT
while kill -0 "$API_PID" 2>/dev/null && kill -0 "$WEB_PID" 2>/dev/null; do sleep 2; done
exit 1
