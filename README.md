# NetCM — Network Config Manager

Replica inspired by **Arista CloudVision** to manage the configuration of **Arista EOS**, **Cisco IOS** and **Cisco IOS XE** network devices.

## Features

- **Device inventory** (EOS, IOS, IOS XE) with **hybrid mode**:
  - **Built-in simulator**: lets you test the entire workflow without physical devices (generates realistic EOS/IOS/IOS XE CLI transcripts and updates the `running-config`).
  - **Real drivers**: **SSH via Netmiko** (EOS, IOS, IOS XE) and **Arista eAPI (JSON-RPC)**.
- **Configlets** (one-to-one association: a device has at most one configlet, a configlet is linked to at most one device):
  - Monospace CLI editor, platform targeting (`EOS`, `IOS`, `IOS XE`, `Multi-platform`).
  - **Versioning & complete revision history**: create a new revision to prepare changes without pushing them.
  - One revision is promoted as **intended configuration**; diffs can be compared against the device `running-config` or another revision.
- **Global search**: header search with quick preview and a dedicated **`/search` results page** (grouped by type, filters, pagination), backed by **Elasticsearch** with automatic SQL fallback when it is not configured or unreachable.
- **Automatic Task & Diff generation**:
  - Assigning a configlet to a device is linkage only. **Promoting a revision to intended** creates the **Task** (push) on the associated device, replacing obsolete `pending` tasks. Each task references the exact promoted revision.
  - **Side-by-side and unified Diff viewer** (`+addition` / `-deletion`).
  - Diff refresh from the active `running-config` and **rollback task** creation from an executed task.
- **Change Controls & Approval**:
  - Task grouping into a Change Control (`Draft` → `Pending approval` → `Approved` → `Executed`).
  - Choose **sequential** or **parallel** execution; parallel workers run across devices while tasks on the same device stay serialized.
  - Mandatory diff review (explicit validation checkbox + comment required when rejecting).
  - Unexecuted Change Controls can be returned to draft or review; any running-config change after approval forces revalidation.
  - **Execution impossible while the Change Control is not approved**.
  - Complete audit log of events.
- **Local authentication & RBAC** (roles can be combined):
  - `Operator`: manages devices, configlets, tasks and submits Change Controls.
  - `Approver`: reviews diffs, approves/rejects and executes Change Controls, including their own.
  - `Administrator`: full access.
- **Internationalization (i18n)**: French and English UI with a language switcher in the header.

## Technical stack

- **Backend**: Python 3.12 · Django 6.0 · Django REST Framework 3.17 · SimpleJWT · Celery 5 · **Django Channels 4 + Daphne (ASGI / WebSockets)** · Redis 7 · PostgreSQL 16 · Netmiko · Requests (eAPI)
- **Frontend**: Angular 21 · **VMware Clarity Design System** (`@clr/angular` 18.6, `@clr/ui` 18.6) · **ngx-translate** (i18n)
- **Deployment**: Docker Compose (PostgreSQL, Redis, Daphne ASGI, Celery Worker, Flower, Nginx)

## Quick start (Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

- Web UI (Angular + Clarity): http://localhost:8080
- Elasticsearch (search backend): http://localhost:9200 (internal to the Compose network)
- Django REST API: http://localhost:8000/api/
- Django Admin: http://localhost:8000/admin/

### Celery monitoring

Flower is included as an internal monitoring service:

- Docker Compose: `flower:5555` on the Compose network; no host port is published.
- Kubernetes: `flower:5555` through a `ClusterIP` service; no Ingress is created.

Set `FLOWER_BASIC_AUTH=user:password` in `.env` for Compose, or add the same `FLOWER_BASIC_AUTH` key to the `ncm-secrets` Kubernetes Secret. Leave it unset only on a trusted private network; task details can contain sensitive information. Use Flower only through your private administration access.

### Demo accounts (created automatically at startup)

| Role | Username | Password |
| --- | --- | --- |
| Operator | `operator` | `operator123` |
| Approver | `approver` | `approver123` |
| Administrator | `admin` | `admin123` |

Users can hold **multiple roles**; permissions are the union of the assigned roles. Administrators can manage accounts (creation, roles, activation/deactivation, password reset) from the **Users** page, restricted to the admin role.

## Local development

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional: enable Elasticsearch search (otherwise SQL fallback is used)
# export ELASTICSEARCH_URL=http://localhost:9200
# python manage.py rebuild_search_index

# Quick SQLite mode (without local PostgreSQL):
export DJANGO_USE_SQLITE=1
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### Backend tests

```bash
cd backend
DJANGO_USE_SQLITE=1 python manage.py test configmanager -v 2
```

### Frontend tests

```bash
cd frontend
npm install
npm start   # proxy /api -> http://localhost:8000
```

### End-to-end tests (Playwright)

The E2E suite covers the critical flows: login, configlet assignment, change control creation/submission and approval/execution. It runs against a real backend (SQLite, simulated devices, eager Celery, in-memory channel layer) and the Angular dev server, both started automatically by Playwright.

```bash
cd frontend
npm run test:e2e
# First run only: npx playwright install --with-deps chromium
```

Tests live in `frontend/e2e/`, configuration in `frontend/playwright.config.ts`. The suite also runs in CI (``E2E tests (Playwright)`` job).

### Translations

UI translations live in `frontend/public/assets/i18n/fr.json` and `frontend/public/assets/i18n/en.json`. Both files must contain the same keys. The default language is French; users can switch to English from the header switcher (choice is stored in `localStorage`).

## Simulator tip

To test error handling when executing a Change Control in simulated mode, add the `__SIMULATE_ERROR__` line in a configlet: the simulator will abort the session and the Change Control will reach the **Executed with errors** status.

## Main API

- `POST /api/auth/token/` — JWT authentication
- `GET /api/dashboard/stats/` — Dashboard metrics
- `GET /api/search/?q=...&types=...&page=...` — Global search (Elasticsearch, SQL fallback)
- `GET/POST /api/devices/` — Device inventory
- `POST /api/devices/{id}/assign-configlet/` — Links (or unlinks) a configlet to a device, without creating a task (rejected with `400` if the configlet is already linked to another device)
- `POST /api/devices/{id}/test-connection/` — Tests connectivity via the driver
- `POST /api/devices/{id}/sync-running-config/` — Retrieves the `running-config` (`?async=1` to run via Celery)
- `GET /api/devices/{id}/diff/` — Live diff (`running` vs `intended`)
- `GET/POST/PATCH /api/configlets/` — Configlet management (metadata only; content changes go through revisions)
- `GET/POST /api/configlets/{id}/revisions/` — Revision history / create a new revision (no task)
- `POST /api/configlets/{id}/promote-revision/` — Promotes a revision to intended and creates the push task(s) on associated devices
- `GET /api/configlets/{id}/revisions/diff/?revision=<id>&compare=running|<revision_id>` — Diff of a revision against the running config or another revision
- `GET /api/tasks/` — Task list
- `GET /api/tasks/{id}/` — Detail and structured side-by-side / unified diff
- `POST /api/tasks/stepped/` — Creates a task with ordered action and non-blocking wait steps
- `POST /api/tasks/os-upgrade/` — Creates an OS upgrade with download, boot-variable, reboot, device-return wait and compliance-verification steps
- `POST /api/tasks/{id}/refresh-diff/` — Recomputes the diff (`?async=1` to run via Celery)
- `POST /api/tasks/{id}/cancel/` — Cancels a pending standalone task or a running task; cancelling a running task in an executing Change Control stops that Change Control (Approver/Admin only)
- `POST /api/change-controls/{id}/cancel/` — Cancels a draft/pending/approved Change Control or stops an executing one and cancels its unfinished tasks
- `POST /api/devices/bulk-apply-intended/` — Forces apply_configlet tasks for a list of devices (`{device_ids: [...]}`), skipping devices without an intended revision
- `POST /api/tasks/{id}/rollback/` — Creates a rollback task
- `GET/POST /api/change-controls/` — Change Control management
- `POST /api/change-controls/{id}/submit/` — Submits for approval
- `POST /api/change-controls/{id}/approve/` — Approves after diff review
- `POST /api/change-controls/{id}/return-to-draft/` — Returns a submitted Change Control to draft
- `POST /api/change-controls/{id}/return-to-review/` — Returns an approved Change Control to review
- `POST /api/change-controls/{id}/reject/` — Rejects and releases tasks
- `POST /api/change-controls/{id}/execute/` — Queues execution of an approved Change Control on Celery (`202 Accepted`)
- `POST /api/change-controls/{id}/retry/` — Retries a Change Control completed with errors, preserving completed tasks and requeueing failed or interrupted tasks
- `POST /api/change-controls/{id}/cancel/` — Stops an executing Change Control and revokes its Celery job
- `GET /api/jobs/{task_id}/` — Status and result of a Celery job

## Execution timeouts and recovery

Celery task limits are configurable with `CELERY_TASK_SOFT_TIME_LIMIT` (default `540` seconds) and `CELERY_TASK_TIME_LIMIT` (default `600` seconds). Before execution and after running-config synchronization, approval hashes are checked; a drift returns the Change Control to `Pending approval` before any apply. Parallel Change Controls use at most `CELERY_PARALLEL_WORKERS` device workers (default `4`). Unexpected worker exceptions are converted into failed execution states instead of leaving tasks running. Retries preserve completed tasks and check the current device configuration before applying an interrupted task again.

Django also reconciles executions whose database activity has exceeded `CELERY_STALE_EXECUTION_TIMEOUT` (default: the hard task limit). The reconciliation runs every `CELERY_STALE_EXECUTION_CHECK_INTERVAL` seconds through Celery Beat, or manually with:

```bash
cd backend
python manage.py recover_stale_executions
```
