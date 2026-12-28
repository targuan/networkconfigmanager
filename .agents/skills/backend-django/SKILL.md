---
name: backend-django
description: Guide for developing on the NetCM Django 6.0 backend (REST API, admin, ASGI/Daphne, Celery, Channels)
---

# Django Backend

## Structure

- `backend/configmanager/` : business module (models, views, serializers, permissions, services, drivers, consumers, tasks).
- `backend/ncm_project/` : project configuration (`settings.py`, `urls.py`, `asgi.py`, `celery.py`).

## Commands

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_USE_SQLITE=1   # local SQLite, no PostgreSQL required
python manage.py migrate
python manage.py test configmanager -v 2
ruff check . && ruff format .   # lint & format (config: backend/pyproject.toml)
```

## Pagination

`list` endpoints are paginated (50/page): responses `{count, next, previous, results}`. `search`, `platform`, `status` filters are supported server-side.

## Conventions

- Tests: `django.test.TestCase` + DRF `APIClient`, with `override_settings(CELERY_TASK_ALWAYS_EAGER=True, CHANNEL_LAYERS={...InMemoryChannelLayer...})`.
- Any model change requires `python manage.py makemigrations`.
- The backend is served as **ASGI by Daphne**: do not run it as pure WSGI when WebSockets are involved.
- Respect RBAC (`OPERATOR`, `APPROVER`, `ADMIN`) and change control invariants (see `docs/adr/0002-change-controls-et-rbac.md`).
- Never commit secrets; configuration is done through environment variables (`.env.example`).
