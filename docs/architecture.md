# Architecture — NetCM

NetCM replicates part of Arista CloudVision for network configuration management (Arista EOS, Cisco IOS, Cisco IOS XE).

## Overview

```
┌────────────┐      ┌──────────────────────────────┐      ┌───────────────┐
│   Browser  │ ───▶ │  Frontend nginx (Angular)    │      │    Admin      │
│  Angular   │      │  :80                         │      │  Django :8000 │
└────────────┘      └──────────┬───────────────────┘      └───────────────┘
                               │ proxy /api/, /admin/, /ws/, /static/
                               ▼
                      ┌──────────────────────────────┐
                      │  Backend Daphne (ASGI) :8000 │
                      │  Django 6 + DRF + Channels   │
                      └──┬─────────────┬─────────────┘
                         │             │
              ┌──────────▼──┐   ┌──────▼───────┐   ┌──────────┐
              │ PostgreSQL  │   │    Redis     │   │  Celery  │
              │   :5432     │   │    :6379     │   │  worker  │
              │ (NFS PVC in │   │  broker +    │   │ (long    │
              │  k8s)       │   │  channels    │   │  tasks)  │
              └─────────────┘   └──────────────┘   └──────────┘
```

## Backend (`backend/`)

Django 6.0 application served as **ASGI by Daphne** (required for Django Channels / WebSockets).

- `ncm_project/` : configuration (`settings.py`, `asgi.py`, `celery.py`, `urls.py`).
  - `urls.py` exposes `/admin/` and `/api/`.
  - Environment variables drive the configuration (see `.env.example`): database, allowed hosts, CORS, Redis, demo seed.
- `configmanager/` : single business module.
  - `models.py` : `User` (RBAC), `Device`, `Configlet`, `ConfigletRevision`, `Task`, `ChangeControl`.
  - `drivers/` : device access abstraction — `factory.py` chooses between `simulator.py` (realistic CLI transcripts) and `real_netmiko.py` (Netmiko SSH + Arista eAPI).
  - `services/` : `task_service.py` (task and diff creation), `diff_engine.py` (side-by-side / unified diffs), `change_control_service.py` (approval workflow), `realtime.py` (real-time notification).
  - `consumers.py` / `routing.py` / `ws_auth.py` : `/ws/` WebSockets for live task logs and statuses.
  - `tasks.py` : Celery tasks for long-running executions.
  - `management/commands/seed_demo.py` : demo account creation.
- `entrypoint.sh` : waits for PostgreSQL, runs `migrate` + `collectstatic` (unless `RUN_MIGRATIONS=false`), optional seed, then execs the command (Daphne or Celery).

## Frontend (`frontend/`)

**Angular 21** application with **VMware Clarity** and **ngx-translate** (i18n FR/EN). Built as static files then served by **nginx** (`nginx.conf`):

- `/` : Angular application (SPA, `try_files ... /index.html`) ;
- `/api/`, `/admin/`, `/ws/` : proxied to `backend:8000` (`/ws/` with WebSocket Upgrade) ;
- `/static/` : served directly from the image (Django static files collected at build, see ADR-0006).

Translations are stored in `public/assets/i18n/fr.json` and `public/assets/i18n/en.json`.

The `backend` service must be reachable under this name on the Docker/Kubernetes network.

## Real-time and long-running tasks

- Long-running task executions are delegated to **Celery** (separate worker, `RUN_MIGRATIONS=false`).
- **Redis** acts as Celery broker and Django Channels channel layer.
- Change Control approvals are bound to running-config hashes; drift returns the Change Control to review before execution.
- **Flower** provides Celery monitoring on the internal `flower:5555` service, without a public host port or Ingress.
- Channels consumers push logs and statuses to the frontend via WebSockets.

## Deployment

- **Docker Compose** : development and demo (`docker-compose.yml`).
- **GitHub Actions** : build and publish `backend` and `frontend` images to GHCR on every push to `main` (see ADR-0005).
- **Kubernetes** : manifests in `k8s/`, persistent PostgreSQL on **NFS** (see ADR-0007).

## Security

- JWT authentication (SimpleJWT) + sessions for Django admin.
- RBAC : Operator / Approver / Administrator; roles can be combined and creators with an approval role can approve their own Change Controls.
- Audit log of change control events.
