#!/usr/bin/env bash
# Convenience launcher for Linux/macOS: Redis (if not running), Celery worker, Celery beat, web app.
# Stop everything with Ctrl+C.
set -e
cd "$(dirname "$0")"
command -v redis-cli >/dev/null && redis-cli ping >/dev/null 2>&1 || { echo "Starting redis-server..."; redis-server --daemonize yes >/dev/null; sleep 1; }
celery -A jobs.celery_app.celery worker --loglevel=info &  W=$!
celery -A jobs.celery_app.celery beat --loglevel=info &    B=$!
trap 'kill $W $B 2>/dev/null' EXIT
python app.py
