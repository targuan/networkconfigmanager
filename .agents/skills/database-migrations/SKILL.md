---
name: database-migrations
description: Guide for working with PostgreSQL, Django migrations and the demo seed
---

# Database and migrations

## Configuration

- Production/demo: **PostgreSQL 16** (`POSTGRES_*` variables).
- Local development and tests: **SQLite** via `DJANGO_USE_SQLITE=1`.
- On Kubernetes: PVC on NFS (see `k8s/nfs.yaml` and ADR-0007).

## Migrations

```bash
cd backend
export DJANGO_USE_SQLITE=1   # for local use without PostgreSQL
python manage.py makemigrations
python manage.py migrate
```

- Never hand-edit an existing migration; create a new one.
- The backend entrypoint runs `migrate` at startup unless `RUN_MIGRATIONS=false` (Celery worker).
- On Kubernetes production, externalize migrations into a Job if desired.

## Demo seed

```bash
python manage.py seed_demo
```

Creates the `operator`, `approver`, `admin` accounts. Disabled in production (`AUTO_SEED_DEMO=false`).
