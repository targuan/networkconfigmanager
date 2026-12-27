# ADR-0001 : Architecture globale

- **Statut :** Accepté
- **Date :** 2026-12

## Contexte

NetCVP doit gérer la configuration d'équipements réseau Arista EOS, Cisco IOS et Cisco IOS XE de manière centralisée, inspirée d'Arista CloudVision : inventaire, configlets versionnés, génération de tâches, diffs et workflow d'approbation.

## Décision

Application monolithique modulaire avec :

- un **backend Django 6.0** (API REST + admin + ASGI) dans `backend/` ;
- un **frontend Angular 21 + Clarity** servi par nginx dans `frontend/` ;
- **PostgreSQL** comme base de données, **Redis** pour Celery et Channels.

Le module métier unique `configmanager` contient models, drivers réseau, services et consumers.

## Conséquences

- Simplicité de développement et de déploiement (Docker Compose unique).
- Le frontend nginx concentre le routage (`/api/`, `/admin/`, `/ws/`, `/static/`), ce qui simplifie l'ingress Kubernetes.
- Une séparation frontend/backend plus fine pourra être étudiée si la charge le justifie.
