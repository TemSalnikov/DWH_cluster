#!/bin/bash
set -e
export PATH="/app/.venv/bin:${PATH}"

# Drivers and Russian catalogs are baked into dwh/superset:6.1.0.
# "previous calendar quarter" is native since Superset 5, so the 4.1.2 patch is skipped.

echo "Init superset"
/docker-entrypoint-initdb.d/superset_init.sh
echo "Start superset"
if superset run --help >/dev/null 2>&1; then
  exec superset run -h 0.0.0.0 -p 8088
fi
exec gunicorn \
  --bind 0.0.0.0:8088 \
  --workers 1 \
  --worker-class gthread \
  --threads 20 \
  --timeout 300 \
  --limit-request-line 0 \
  --limit-request-field_size 0 \
  "superset.app:create_app()"
