# Observability — Prometheus & Grafana

Monitoring stack for NetCM: Prometheus metrics exposed by the backend on `/metrics` (django-prometheus + custom `ncm_*` metrics), structured JSON logs, and a preconfigured Grafana dashboard.

## Local startup

The observability stack uses the **same Docker network** as the application so Prometheus can scrape the backend. Start both Compose files together:

```bash
docker compose -f docker-compose.yml -f observability/docker-compose.yml up --build
```

- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (default credentials `admin` / `admin`, to be changed via `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`)
- Provisioned dashboard: **NetCM — Observability overview** (HTTP requests, Celery tasks, WebSocket connections and messages)

## Exposed metrics

- Standard django-prometheus metrics (`django_http_*`, `django_db_*`, `python_*`, `process_*`)
- Custom metrics (`backend/configmanager/metrics.py`) :
  - `ncm_tasks_started_total`, `ncm_tasks_completed_total`, `ncm_tasks_failed_total` (labels: `task_type`)
  - `ncm_websocket_connections` (label: `consumer`)
  - `ncm_websocket_messages_total` (labels: `consumer`, `event_type`)
  - `ncm_drifts_detected_total` (proactive drift detection)

## Structured logs

The backend and Celery emit **JSON** logs by default (one object per line, including a `message` field), usable with Loki, Elasticsearch or any log aggregation tool.

For readable logs in local development:

```bash
export DJANGO_LOG_FORMAT=console
```

Log level configurable via `DJANGO_LOG_LEVEL` (default `INFO`).

## Kubernetes production

- Prometheus scraping on the `backend` service (`/metrics` path).
- Centralize JSON logs from backend and celery-worker pods.
- Import the `grafana/dashboards/netcm-overview.json` dashboard into your Grafana instance.
