# ADR-0004: Real-time — WebSockets, Celery and Redis

- **Status:** Accepted
- **Date:** 2026-12 (PR #1)

## Context

Configuration executions are long and the user must follow logs and statuses live, without reloading.

## Decision

- **Django Channels 4 + Daphne (ASGI)** to serve `/ws/` WebSockets.
- **Celery 5** for long-running tasks (change control execution), with a dedicated worker (`RUN_MIGRATIONS=false`).
- **Redis 7** as Celery broker and Channels channel layer.
- Frontend nginx proxies `/ws/` to Daphne with WebSocket Upgrade support.

## Consequences

- The backend must be served as ASGI (Daphne), not pure WSGI gunicorn.
- Redis is required in deployment; without it, tests use an in-memory channel layer and `CELERY_TASK_ALWAYS_EAGER`.
- Non-persistent Redis: queues are lost on restart (acceptable for this use case).
