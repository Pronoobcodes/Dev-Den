#!/usr/bin/env bash
# Note: with SQLite on Render's ephemeral disk, data resets on every deploy until Postgres is configured.
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
