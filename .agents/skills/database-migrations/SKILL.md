---
name: database-migrations
description: Guide pour travailler avec PostgreSQL, les migrations Django et le seed de démonstration
---

# Base de données et migrations

## Configuration

- Production/démo : **PostgreSQL 16** (variables `POSTGRES_*`).
- Développement local et tests : **SQLite** via `DJANGO_USE_SQLITE=1`.
- En Kubernetes : PVC sur NFS (voir `k8s/nfs.yaml` et ADR-0007).

## Migrations

```bash
cd backend
export DJANGO_USE_SQLITE=1   # pour un usage local sans PostgreSQL
python manage.py makemigrations
python manage.py migrate
```

- Ne jamais éditer à la main une migration existante ; en créer une nouvelle.
- Le entrypoint du backend lance `migrate` au démarrage sauf si `RUN_MIGRATIONS=false` (worker Celery).
- En production Kubernetes, prévoir l'externalisation des migrations dans un Job si souhaité.

## Seed de démonstration

```bash
python manage.py seed_demo
```

Crée les comptes `operateur`, `approbateur`, `admin`. Désactivé en production (`AUTO_SEED_DEMO=false`).
