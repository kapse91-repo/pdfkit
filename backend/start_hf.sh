#!/bin/bash
set -euo pipefail

mkdir -p /tmp/pdfkit /tmp/redis

redis-server --bind 127.0.0.1 --port 6379 --dir /tmp/redis --save "" --appendonly no --daemonize yes

celery -A core.jobs.celery_app worker -B -s /tmp/celerybeat-schedule --loglevel=info --concurrency=2 &

exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-7860}" --proxy-headers --forwarded-allow-ips="*"
