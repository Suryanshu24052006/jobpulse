#!/usr/bin/env bash
# Runs the API, scheduler and worker side by side in one container.
set -e
alembic upgrade head

METRICS_PORT=9100 python -m app.scheduler &
METRICS_PORT=9101 python -m app.worker &
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --proxy-headers --forwarded-allow-ips='*' --no-access-log &

# If any of them stops, stop the container too, so the host starts a fresh one.
trap 'kill $(jobs -p) 2>/dev/null' EXIT TERM INT
wait -n
