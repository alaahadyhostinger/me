#!/bin/sh
# Prepare the database, make sure the /alaa showcase exists, then serve.
set -e
python manage.py migrate --noinput
python manage.py createcachetable
python manage.py seed_alaa
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-3}" --timeout 300 --access-logfile - --forwarded-allow-ips="*"
