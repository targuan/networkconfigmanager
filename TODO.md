# TODO — Possible improvements

Improvement ideas for NetCM, organized by category. Already completed items are listed at the end of the file for reference.

## Frontend / UX

- [x] **E2E tests**: Playwright suite in `frontend/e2e/` covering login, configlet assignment and change control creation/approval/execution (also runs in CI)
- [x] **Internationalization (i18n)**: French and English support with ngx-translate and a header language switcher
- [ ] **WCAG accessibility**: audit and fix remaining gaps (keyboard navigation, screen readers, contrasts)
- [ ] **Customizable dashboard**: configurable widgets per user
- [ ] **Custom Clarity theme**: adapt colors and typography to the NetCM charter
- [ ] **Dark mode**: propose a dark theme

## Backend / API

- [ ] **Extended backend tests**: increase test coverage on devices, configlets and change-controls endpoints
- [ ] **Interactive API documentation**: expose an OpenAPI/Swagger UI for the REST API
- [ ] **Rate limiting**: protect endpoints with throttling (e.g. Django Ratelimit)
- [ ] **Audit logs**: track user actions (who deployed which config, when)
- [ ] **Redis cache**: cache large listings (devices, configlets)
- [ ] **Webhooks**: notify external systems on events (drift detected, task completed)
- [ ] **Bulk import/export**: import/export configlets or devices via CSV/JSON

## Configlets / devices

- [ ] **Configlet versioning**: already done — revision history with per-version content; a one-click rollback could be added
- [ ] **Advanced diff**: richer configuration comparator (ignore certain blocks, alignment)
- [ ] **Validation before deployment**: check config syntax before pushing to the device
- [ ] **Device backup/restore**: back up and restore a device config from the UI

## DevOps / Production

- [ ] **Prometheus alerting**: define Alertmanager rules (drift detected, failing tasks, pod down)
- [ ] **Automatic PostgreSQL backups**: scheduled job with retention
- [ ] **Kubernetes HA**: scale deployments to multi-replicas with HPA
- [ ] **Docker image E2E tests**: scan images (Trivy) in CI
- [ ] **Preview environments**: deploy an ephemeral preview per PR

## Already done

- Angular templates and styles extracted into dedicated files
- CI lint/tests, DRF pagination, Vitest tests
- Rename NetCVP → NetCM
- Observability (Prometheus/Grafana, JSON logs, custom metrics) and K8s migration Job
- ESLint debt resolved, basic accessibility
- Lists and details separated, filters/pagination persisted in URL
- Breadcrumbs on detail pages
- Task detail page
- Bulk configlet assignment from the devices datagrid
- Global search in the header + card view for inventory
- Proactive drift detection and running-config history archive
- State management migration to Angular signals
- Lazy loading of routes (initial bundle reduced from ~1 MB to ~76 kB)
- Frontend i18n (FR/EN) with ngx-translate and language switcher
- Source code, comments and documentation switched to English
