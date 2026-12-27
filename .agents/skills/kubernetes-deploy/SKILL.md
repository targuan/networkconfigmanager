---
name: kubernetes-deploy
description: Guide pour déployer NetCVP sur Kubernetes (manifestes k8s/, PostgreSQL sur NFS)
---

# Déploiement Kubernetes

## Manifeste

Tous les manifestes sont dans `k8s/` et s'assemblent via `kustomization.yaml` :

```bash
# Après adaptation des fichiers ci-dessous
kubectl apply -k k8s/
```

## À adapter avant déploiement

- `k8s/secret.yaml` : vraies valeurs de `POSTGRES_PASSWORD` et `DJANGO_SECRET_KEY` (ou gestionnaire de secrets).
- `k8s/nfs.yaml` : `server` et `path` NFS, capacité du PV/PVC.
- `k8s/configmap.yaml` : `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`.
- `k8s/ingress.yaml` : nom d'hôte, classe d'ingress, TLS.
- Accès aux images GHCR : package public ou secret de pull image.

## Architecture déployée

- PostgreSQL 16 StatefulSet avec PV/PVC NFS.
- Redis (broker Celery + channels).
- Backend Daphne + worker Celery (images GHCR).
- Frontend nginx (2 replicas) + Ingress unique ; nginx route `/api/`, `/admin/`, `/ws/` vers le service `backend`.

## Production

`AUTO_SEED_DEMO=false`, `ALLOW_ADMIN_SELF_APPROVAL=false`, `DJANGO_DEBUG=false` sont déjà positionnés dans la ConfigMap.
