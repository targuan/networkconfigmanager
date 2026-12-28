---
name: kubernetes-deploy
description: Guide for deploying NetCM on Kubernetes (k8s/ manifests, PostgreSQL on NFS)
---

# Kubernetes deployment

## Manifests

All manifests are in `k8s/` and assembled via `kustomization.yaml` :

```bash
# After adapting the files below
kubectl apply -k k8s/
```

## To adapt before deployment

- `k8s/secret.yaml` : real `POSTGRES_PASSWORD` and `DJANGO_SECRET_KEY` values (or a secrets manager).
- `k8s/nfs.yaml` : NFS `server` and `path`, PV/PVC capacity.
- `k8s/configmap.yaml` : `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`.
- `k8s/ingress.yaml` : hostname, ingress class, TLS.
- GHCR image access: public package or image pull secret.

## Deployed architecture

- PostgreSQL 16 StatefulSet with NFS PV/PVC.
- Redis (Celery broker + channels).
- Daphne backend + Celery worker (GHCR images).
- Frontend nginx (2 replicas) + single Ingress ; nginx routes `/api/`, `/admin/`, `/ws/` to the `backend` service.

## Production

`AUTO_SEED_DEMO=false`, `ALLOW_ADMIN_SELF_APPROVAL=false`, `DJANGO_DEBUG=false` are already set in the ConfigMap.
