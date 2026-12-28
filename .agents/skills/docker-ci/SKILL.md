---
name: docker-ci
description: Guide for building Docker images and working on the GHCR publication CI workflow
---

# Docker and CI

## Images

- **Backend**: `backend/Dockerfile` (Python 3.12-slim, Daphne ASGI on port 8000). Entrypoint: `entrypoint.sh` (PostgreSQL wait, migrate, collectstatic, optional seed).
- **Frontend**: `frontend/Dockerfile` (Angular build + `backend-static` stage for `collectstatic`, final nginx image). **The build context is the repository root.**

## Commands

```bash
docker compose up --build          # full stack
docker build -f backend/Dockerfile backend
docker build -f frontend/Dockerfile .   # root context required
```

## CI workflow

`.github/workflows/docker-publish.yml` builds and pushes images to GHCR:

- `ghcr.io/targuan/networkconfigmanager-backend`
- `ghcr.io/targuan/networkconfigmanager-frontend`

Tags: branch, Git tag, `sha-<commit>`, `latest` on `main`. No push on pull requests.

## Attention points

- Any change touching the frontend build (new folder to copy, etc.) must keep the root context and update `docker-compose.yml` and the CI workflow.
- Django statics (admin) are included in the frontend image via `collectstatic` (ADR-0006).
