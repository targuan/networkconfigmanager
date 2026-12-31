# AGENTS.md — Coding agent instructions

This file guides coding agents (Vibe, Copilot, etc.) contributing to **NetCM — Network Config Manager**.

NetCM is a replica inspired by Arista CloudVision to manage the configuration of **Arista EOS**, **Cisco IOS** and **Cisco IOS XE** network devices: inventory, versioned configlets, task/diff generation, change controls with RBAC approval, and real-time via WebSockets.

The source code, comments, commit messages and documentation are written in **English**. The UI supports French and English through ngx-translate (see `frontend/public/assets/i18n/`).

## Repository structure

```
backend/                  Django 6.0 application (REST API, admin, ASGI/Daphne, Celery)
  configmanager/          Main business module (models, views, services, drivers, consumers)
  ncm_project/            Project configuration (settings, urls, asgi, celery)
frontend/                 Angular 21 + VMware Clarity application
  src/app/                TypeScript components, services and models
  public/assets/i18n/        Translation files (fr.json, en.json)
  nginx.conf              Serves the frontend, proxies /api/, /admin/, /ws/ to backend
k8s/                      Kubernetes deployment manifests (PostgreSQL on NFS)
.github/workflows/        CI: build and publish Docker images to GHCR
docs/                     Architecture and ADRs (docs/adr/)
.agents/skills/           Skills for coding agents
.github/agents/           Custom agent definitions
```

## Technical stack

- **Backend**: Python 3.12, Django 6.0, Django REST Framework 3.17, SimpleJWT, Celery 5, Django Channels 4 + Daphne (ASGI/WebSockets), Redis 7, PostgreSQL 16, Netmiko, Requests
- **Frontend**: Angular 21, VMware Clarity (`@clr/angular` 18.6), RxJS, ngx-translate, native WebSockets
- **DevOps**: Docker Compose, Docker images published to GHCR, Kubernetes (PostgreSQL on NFS)

## Essential commands

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# SQLite mode for local development and tests (no PostgreSQL required)
export DJANGO_USE_SQLITE=1

python manage.py migrate
python manage.py seed_demo        # demo accounts (operator/approver/admin)
python manage.py runserver

# Tests (15 tests in configmanager/tests.py)
python manage.py test configmanager -v 2

# Lint & format (Ruff, configuration in backend/pyproject.toml)
ruff check .
ruff format .
```

### Frontend

```bash
cd frontend
npm install
npm start          # ng serve with /api -> http://localhost:8000 proxy
npm run build      # production build
npm test           # unit tests (Vitest via @angular/build:unit-test)
npm run test:e2e   # E2E tests (Playwright, starts backend + frontend automatically)
npm run lint       # ESLint (angular-eslint)
npm run format:check # Prettier --check
```

### Docker Compose (full stack)

```bash
cp .env.example .env
docker compose up --build
```

### Kubernetes

```bash
# First adapt k8s/secret.yaml, k8s/nfs.yaml and the domain in k8s/ingress.yaml
kubectl apply -k k8s/
```

## Contribution conventions

- **Lint & format enforced**: Ruff for the backend (`backend/pyproject.toml`), ESLint (angular-eslint) and Prettier for the frontend. Run the checks before committing; CI runs them too.
- Accessibility and style ESLint rules (`prefer-inject`, associated labels, keyboard navigation) are set to `error`: do not disable them or downgrade them to warnings.
- Backend tests use Django `TestCase` + DRF `APIClient`, with `CELERY_TASK_ALWAYS_EAGER=True` and an in-memory channel layer (`override_settings`). Follow this pattern for any new test.
- Frontend tests use Vitest with `.spec.ts` files next to the tested services.
- E2E tests use Playwright (`frontend/e2e/`, config `frontend/playwright.config.ts`): they start the backend (SQLite + `CELERY_TASK_ALWAYS_EAGER=1` + in-memory channel layer, no Redis needed) and the Angular dev server automatically. Cover critical flows (login, configlet assignment, change control approval/execution). Run with `npm run test:e2e` (first run: `npx playwright install --with-deps chromium`).
- Clarity datagrid selection requires `[clrDgSelectionType]="'multi'"` on `clr-datagrid` ; binding `clrDgSelected` alone renders no checkboxes.
- **API pagination**: DRF `list` endpoints are paginated (`PageNumberPagination`, 50 items per page). Responses have the shape `{count, next, previous, results}`; the frontend uses the `app-pagination` component and passes filters (`search`, `platform`, `status`, `page`) to the server.
- **i18n**: any new UI text must be added as a key in both `frontend/public/assets/i18n/fr.json` and `en.json` (keys must stay in sync). Use the `translate` pipe in templates and `translate.instant()` in TypeScript.
- Write commits and PRs in English; short, descriptive commit messages are expected.
- Any Django model change requires a migration (`python manage.py makemigrations`).
- Open a PR with a clear description (Summary / Verification) and make CI pass before requesting review.

## Business attention points

- **RBAC**: `OPERATOR`, `APPROVER`, `ADMIN`. The Approver or Administrator role remains mandatory; creators with an approval role may approve their own change control.
- **One-to-one configlet association**: a configlet can be linked to at most one device (`Device.configlet` is a `OneToOneField`). Assigning an already-used configlet is rejected with `400`; the device assign modal only offers free configlets. The devices bulk-assign feature was removed.
- **Configlet model**: `Configlet` only stores `name`, `description` and `platform`. `content`, `version`, `created_by`, `updated_by`, `created_at` and `updated_at` are **computed properties** derived from the associated `ConfigletRevision` rows (latest revision for content/version/updated_*, first revision for created_*). Creating or updating a configlet always goes through `ConfigletRevision` — never write these values directly on `Configlet`.
- **Change Controls**: execution is impossible while the change control is not approved; a rejection requires a comment. Unexecuted Change Controls can return to draft/review, and running-config drift after approval requires revalidation.
- **Simulator mode**: devices in `SIMULATED` mode never touch real equipment. The `__SIMULATE_ERROR__` line in a configlet simulates an execution error.
- **Migrations at startup**: the backend entrypoint runs `migrate` and `collectstatic` unless `RUN_MIGRATIONS=false` (Celery worker). In production, `AUTO_SEED_DEMO=false`.
- **Proactive drift detection**: the `celery_beat` service schedules `configmanager.detect_drift` (interval via `DRIFT_DETECTION_INTERVAL_SECONDS`, default 900s) which resynchronizes real-mode devices and alerts on new drifts (metric `ncm_drifts_detected_total`).
- **Running-config archive**: each synchronization creates a `RunningConfigSnapshot`; the `/api/devices/{id}/config-history/` endpoint lists snapshots and compares a snapshot with the current running-config.
- **Django static files** (admin): collected at frontend image build and served by nginx via `/static/` (alias). Do not proxy them to the backend.
- **WebSockets**: frontend nginx proxies `/ws/` to the Daphne backend with Upgrade support; any change to this path must preserve upgrade handling.
- **Secrets**: never commit real secret values (passwords, Django keys). Use the `k8s/secret.yaml` templates or a secrets manager.

## Resources

- [docs/architecture.md](docs/architecture.md) — detailed architecture description
- [docs/adr/](docs/adr/) — architecture decisions (ADR)
- [CONTRIBUTING.md](CONTRIBUTING.md) — contribution process
- Skills available in [.agents/skills/](.agents/skills/) and custom agents in [.github/agents/](.github/agents/)
