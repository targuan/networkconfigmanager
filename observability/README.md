# Observability — Prometheus & Grafana

Stack de monitoring pour NetCM : metrics Prometheus exposées par le backend sur `/metrics` (django-prometheus + metrics custom `ncm_*`), logs structurés JSON, et dashboard Grafana préconfiguré.

## Lancement local

La stack observability utilise le **même réseau Docker** que l'application pour que Prometheus puisse scraper le backend. Lancez les deux fichiers Compose ensemble :

```bash
docker compose -f docker-compose.yml -f observability/docker-compose.yml up --build
```

- Prometheus : http://localhost:9090
- Grafana : http://localhost:3000 (identifiants par défaut `admin` / `admin`, à changer via `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`)
- Dashboard provisionné : **NetCM — Observability overview** (requêtes HTTP, tâches Celery, connexions et messages WebSocket)

## Metrics exposées

- Métriques standard django-prometheus (`django_http_*`, `django_db_*`, `python_*`, `process_*`)
- Métriques custom (`backend/configmanager/metrics.py`) :
  - `ncm_tasks_started_total`, `ncm_tasks_completed_total`, `ncm_tasks_failed_total` (labels : `task_type`)
  - `ncm_websocket_connections` (label : `consumer`)
  - `ncm_websocket_messages_total` (labels : `consumer`, `event_type`)

## Logs structurés

Le backend et Celery émettent des logs **JSON** par défaut (un objet par ligne, champ `message` inclus), utilisables avec Loki, Elasticsearch ou tout aggregation de logs.

Pour des logs lisibles en développement local :

```bash
export DJANGO_LOG_FORMAT=console
```

Niveau de log configurable via `DJANGO_LOG_LEVEL` (défaut `INFO`).

## Production Kubernetes

- Scraper Prometheus sur le service `backend` (chemin `/metrics`).
- Centraliser les logs JSON des pods backend et celery-worker.
- Importer le dashboard `grafana/dashboards/netcm-overview.json` dans votre instance Grafana.
