#!/bin/sh
set -e

mkdir -p "${ANCHORS_DIR:-/data/anchors}"
if [ ! -f "${DATABASE_PATH:-/data/aeroloop.db}" ] && [ -f /app/seed/aeroloop.db ]; then
  cp /app/seed/aeroloop.db "${DATABASE_PATH:-/data/aeroloop.db}"
fi

exec uvicorn main:app --host 0.0.0.0 --port 8080 --app-dir /app/backend
