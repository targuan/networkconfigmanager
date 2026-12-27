---
name: docker-ci
description: Guide pour builder les images Docker et travailler sur le workflow CI de publication GHCR
---

# Docker et CI

## Images

- **Backend** : `backend/Dockerfile` (Python 3.12-slim, Daphne ASGI sur le port 8000). Entrypoint : `entrypoint.sh` (attente PostgreSQL, migrate, collectstatic, seed optionnel).
- **Frontend** : `frontend/Dockerfile` (build Angular + stage `backend-static` pour `collectstatic`, image nginx finale). **Le contexte de build est la racine du dépôt.**

## Commandes

```bash
docker compose up --build          # stack complète
docker build -f backend/Dockerfile backend
docker build -f frontend/Dockerfile .   # contexte racine obligatoire
```

## Workflow CI

`.github/workflows/docker-publish.yml` build et pousse les images sur GHCR :

- `ghcr.io/targuan/networkconfigmanager-backend`
- `ghcr.io/targuan/networkconfigmanager-frontend`

Tags : branche, tag Git, `sha-<commit>`, `latest` sur `main`. Pas de push sur les pull requests.

## Points d'attention

- Tout changement qui touche au build frontend (nouveau dossier à copier, etc.) doit conserver le contexte racine et mettre à jour `docker-compose.yml` et le workflow CI.
- Les statics Django (admin) sont inclus dans l'image frontend via `collectstatic` (ADR-0006).
