---
name: backend-django
description: Guide pour développer sur le backend Django 6.0 (API REST, admin, ASGI/Daphne, Celery, Channels) de NetCVP
---

# Backend Django

## Structure

- `backend/configmanager/` : module métier (modèles, vues, serializers, permissions, services, drivers, consumers, tasks).
- `backend/ncm_project/` : configuration projet (`settings.py`, `urls.py`, `asgi.py`, `celery.py`).

## Commandes

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_USE_SQLITE=1   # SQLite local, pas de PostgreSQL requis
python manage.py migrate
python manage.py test configmanager -v 2
ruff check . && ruff format .   # lint & format (config: backend/pyproject.toml)
```

## Pagination

Les endpoints `list` sont paginés (50/page) : réponses `{count, next, previous, results}`. Les filtres `search`, `platform`, `status` sont supportés côté serveur.

## Conventions

- Tests : `django.test.TestCase` + DRF `APIClient`, avec `override_settings(CELERY_TASK_ALWAYS_EAGER=True, CHANNEL_LAYERS={...InMemoryChannelLayer...})`.
- Toute modification de modèle exige `python manage.py makemigrations`.
- Le backend est servi en **ASGI par Daphne** : ne pas le faire tourner en WSGI pur si des WebSockets sont en jeu.
- Respecter la RBAC (`OPERATOR`, `APPROVER`, `ADMIN`) et les invariants des change controls (voir `docs/adr/0002-change-controls-et-rbac.md`).
- Ne jamais committer de secrets ; la configuration se fait par variables d'environnement (`.env.example`).
