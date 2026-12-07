#!/bin/sh
set -eu
python /app/manage.py migrate --noinput --no-color
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2
