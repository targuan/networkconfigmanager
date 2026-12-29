# ADR-0010: Elasticsearch search backend and dedicated results page

- **Status:** Accepted
- **Date:** 2026-12

## Context

The header search runs four SQL `icontains` queries in parallel and shows a dropdown. There is no dedicated results page and no full-text engine. A dedicated, paginated search results page and a real search backend are needed.

## Decision

- New **`/search` page**: results grouped by type (devices, configlets, tasks, change controls), type filter, server-side pagination, query state in the URL (`?q=...&type=...&page=...`). The header keeps its debounced preview dropdown (top 5 per type) and links to the full results page.
- New endpoint **`GET /api/search/?q=...&types=...&page=...&page_size=...`** returning normalized groups `{type, total, results: [{id, label, detail}]}`.
- **Elasticsearch 8** as the search backend, one index per object type (`ncm_devices`, `ncm_configlets`, `ncm_tasks`, `ncm_change_controls`), queried with `multi_match`.
- **Indexing**: Django `post_save`/`post_delete` signals (including `ConfigletRevision` to refresh configlet content) schedule index updates `on_commit`; a `rebuild_search_index` management command drops and rebuilds all indices.
- **Resilience**: when `ELASTICSEARCH_URL` is empty or Elasticsearch is unreachable, the endpoint automatically **falls back to the previous SQL queries**, so development, CI and E2E tests work without Elasticsearch. Indexing failures are logged and never break saves.
- **Deployment**: `elasticsearch` service in `docker-compose.yml` (single-node, security disabled, `es_data` volume, healthcheck) and `ELASTICSEARCH_URL` provided to backend, Celery worker and beat.

## Consequences

- Search quality improves (tokenized full-text) while existing installations keep working through the SQL fallback.
- Running `rebuild_search_index` after enabling Elasticsearch on an existing database is required to populate the indices (signals only index new changes).
- Kubernetes manifests do not include Elasticsearch yet; set `ELASTICSEARCH_URL` to an external cluster there.
