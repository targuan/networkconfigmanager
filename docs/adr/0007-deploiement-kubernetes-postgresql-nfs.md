# ADR-0007 : Déploiement Kubernetes avec PostgreSQL sur NFS

- **Statut :** Accepté
- **Date :** 2026-12 (PR #4)

## Contexte

La production cible Kubernetes. La base de données doit avoir une persistance fiable sur un stockage réseau (NFS).

## Décision

Manifestes dans `k8s/`, deployables avec `kubectl apply -k k8s/` :

- **PostgreSQL 16** en StatefulSet (1 replica), avec **PersistentVolume NFS** et **PersistentVolumeClaim** (`nfs.yaml`) montés sur `/var/lib/postgresql/data`.
- **Redis** en Deployment (broker Celery + channels, sans persistance).
- **Backend** (Daphne) et **worker Celery** sur les images GHCR, avec probes de santé.
- **Frontend** nginx (2 replicas) et **Ingress** unique pointant sur le frontend, qui route `/api/`, `/admin/`, `/ws/` vers le service backend.
- **ConfigMap** pour la configuration non sensible, **Secret** template pour les mots de passe et la clé Django.
- Production : `AUTO_SEED_DEMO=false`, `ALLOW_ADMIN_SELF_APPROVAL=false`, `DJANGO_DEBUG=false`.

## Conséquences

- Avant déploiement : renseigner les secrets, adapter le serveur/path NFS, le domaine, le CORS et la classe d'ingress.
- Le cluster doit pouvoir tirer les images GHCR (package public ou secret de pull).
- Pour aller plus loin : externaliser les migrations dans un Job Kubernetes et dimensionner Redis avec persistance si nécessaire.
