# ADR-0007: Kubernetes deployment with PostgreSQL on NFS

- **Status:** Accepted
- **Date:** 2026-12 (PR #4)

## Context

Production targets Kubernetes. The database must have reliable persistence on network storage (NFS).

## Decision

Manifests in `k8s/`, deployable with `kubectl apply -k k8s/`:

- **PostgreSQL 16** in StatefulSet (1 replica), with **NFS PersistentVolume** and **PersistentVolumeClaim** (`nfs.yaml`) mounted on `/var/lib/postgresql/data`.
- **Redis** in Deployment (Celery broker + channels, without persistence).
- **Backend** (Daphne) and **Celery worker** on GHCR images, with health probes. Migrations are no longer run at pod startup (`RUN_MIGRATIONS=false`): they are externalized into a Kubernetes **Job** `db-migrate` (`k8s/migration-job.yaml`) to run before starting or scaling backend pods.
- **Frontend** nginx (2 replicas) and a single **Ingress** pointing to the frontend, which routes `/api/`, `/admin/`, `/ws/` to the backend service.
- **ConfigMap** for non-sensitive configuration, **Secret** template for passwords and the Django key.
- Production: `AUTO_SEED_DEMO=false`, `ALLOW_ADMIN_SELF_APPROVAL=false`, `DJANGO_DEBUG=false`.

## Consequences

- Before deployment: fill in secrets, adapt the NFS server/path, domain, CORS and ingress class.
- The cluster must be able to pull GHCR images (public package or pull secret).
- Deploy the `db-migrate` Job and wait for its completion before starting backend pods.
- Going further: size Redis with persistence if needed.
