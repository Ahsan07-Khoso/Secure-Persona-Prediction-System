#!/bin/sh
# Container start-up: prepare the database and static files, then hand over to Gunicorn.
set -e
cd /app/backend

# Migrations should be generated on a developer machine and committed. If a fresh checkout has
# none yet (first deployment), create them here so the app can still start.
if ! ls accounts/migrations/0001_*.py >/dev/null 2>&1; then
  echo "entrypoint: no migration files found; generating them (commit migrations to avoid this)."
  python manage.py makemigrations --noinput
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput --verbosity 0
python manage.py register_persona_model            # idempotent: registers the shipped K-Means model
python manage.py bootstrap_admin                   # idempotent: first admin from ADMIN_* variables
if [ "${SEED_DEMO:-False}" = "True" ]; then
  python manage.py seed_demo || echo "entrypoint: demo data not created (already present, or DEMO_PASSWORD missing)."
fi

# Free hosting tiers have ~512 MB RAM: 1 worker x 4 threads fits comfortably with scikit-learn loaded.
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-1}" --threads "${GUNICORN_THREADS:-4}" --worker-class gthread \
  --timeout 120 --forwarded-allow-ips="*" \
  --access-logfile - --error-logfile -
