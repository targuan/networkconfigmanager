#!/bin/sh
set -e

if [ "${DJANGO_USE_SQLITE:-0}" != "1" ]; then
  echo "Attente de PostgreSQL (${POSTGRES_HOST:-postgres}:${POSTGRES_PORT:-5432})..."
  while ! nc -z "${POSTGRES_HOST:-postgres}" "${POSTGRES_PORT:-5432}"; do
    sleep 1
  done
  echo "PostgreSQL disponible."
fi

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  python manage.py migrate --noinput
  python manage.py collectstatic --noinput
fi

if [ "${AUTO_SEED_DEMO:-true}" = "true" ]; then
  python manage.py seed_demo || true
fi

exec "$@"
