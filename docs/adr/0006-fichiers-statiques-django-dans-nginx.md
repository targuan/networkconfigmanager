# ADR-0006: Django static files served by the frontend nginx

- **Status:** Accepted
- **Date:** 2026-12 (PR #3)

## Context

Django admin needs static files (CSS, JS, images) under `/static/`. Previously, nginx proxied `/static/` to the backend, which added an unnecessary dependency and loaded Daphne.

## Decision

- The **frontend** image build runs from the repository root and includes a `backend-static` stage that installs Python dependencies and runs `collectstatic` (SQLite mode).
- Collected files are copied into the nginx image (`/usr/share/nginx/static`).
- nginx serves `/static/` directly via `alias`, without proxying to the backend.
- The `/api/`, `/admin/` and `/ws/` proxies to the backend are unchanged.

## Consequences

- The frontend build context is the repository root (Dockerfile, `docker-compose.yml`, CI workflow).
- Statics are frozen to the frontend image version: they are rebuilt on every image build.
- The backend still runs `collectstatic` at startup for its internal use (whitenoise).
