# Architecture — NetCVP

NetCVP réplique une partie d'Arista CloudVision pour la gestion de configuration réseau (Arista EOS, Cisco IOS, Cisco IOS XE).

## Vue d'ensemble

```
┌────────────┐      ┌──────────────────────────────┐      ┌───────────────┐
│   Browser  │ ───▶ │  Frontend nginx (Angular)    │      │    Admin      │
│  Angular   │      │  :80                         │      │  Django :8000 │
└────────────┘      └──────────┬───────────────────┘      └───────────────┘
                               │ proxy /api/, /admin/, /ws/, /static/
                               ▼
                      ┌──────────────────────────────┐
                      │  Backend Daphne (ASGI) :8000 │
                      │  Django 6 + DRF + Channels   │
                      └──┬─────────────┬─────────────┘
                         │             │
              ┌──────────▼──┐   ┌──────▼───────┐   ┌──────────┐
              │ PostgreSQL  │   │    Redis     │   │  Celery  │
              │   :5432     │   │    :6379     │   │  worker  │
              │ (PVC NFS en │   │  broker +    │   │ (tâches  │
              │  k8s)       │   │  channels    │   │  longues)│
              └─────────────┘   └──────────────┘   └──────────┘
```

## Backend (`backend/`)

Application Django 6.0 servie en **ASGI par Daphne** (nécessaire pour Django Channels / WebSockets).

- `ncm_project/` : configuration (`settings.py`, `asgi.py`, `celery.py`, `urls.py`).
  - `urls.py` expose `/admin/` et `/api/`.
  - Variables d'environnement pilotent la configuration (voir `.env.example`) : base de données, hosts autorisés, CORS, Redis, seed de démo.
- `configmanager/` : module métier unique.
  - `models.py` : `User` (RBAC), `Device`, `Configlet`, `ConfigletRevision`, `Task`, `ChangeControl`.
  - `drivers/` : abstraction d'accès aux équipements — `factory.py` choisit entre `simulator.py` (transcripts CLI réalistes) et `real_netmiko.py` (SSH Netmiko + Arista eAPI).
  - `services/` : `task_service.py` (création des tâches et diffs), `diff_engine.py` (diffs côte à côte / unifiés), `change_control_service.py` (workflow d'approbation), `realtime.py` (notification temps réel).
  - `consumers.py` / `routing.py` / `ws_auth.py` : WebSockets `/ws/` pour les logs et statuts de tâches en direct.
  - `tasks.py` : tâches Celery pour les exécutions longues.
  - `management/commands/seed_demo.py` : création des comptes de démonstration.
- `entrypoint.sh` : attend PostgreSQL, lance `migrate` + `collectstatic` (sauf `RUN_MIGRATIONS=false`), seed optionnel, puis exec la commande (Daphne ou Celery).

## Frontend (`frontend/`)

Application **Angular 21** avec **VMware Clarity**. Buildée en statique puis servie par **nginx** (`nginx.conf`) :

- `/` : application Angular (SPA, `try_files ... /index.html`) ;
- `/api/`, `/admin/`, `/ws/` : proxifiés vers `backend:8000` (`/ws/` avec Upgrade WebSocket) ;
- `/static/` : servi directement depuis l'image (fichiers statiques Django collectés au build, voir ADR-0006).

Le service `backend` doit être joignable sous ce nom dans le réseau Docker/Kubernetes.

## Temps réel et tâches longues

- Les exécutions de tâches longues sont déléguées à **Celery** (worker séparé, `RUN_MIGRATIONS=false`).
- **Redis** sert de broker Celery et de channel layer Django Channels.
- Les consumers Channels poussent logs et statuts vers le frontend via WebSockets.

## Déploiement

- **Docker Compose** : développement et démo (`docker-compose.yml`).
- **GitHub Actions** : build et publication des images `backend` et `frontend` sur GHCR à chaque push sur `main` (voir ADR-0005).
- **Kubernetes** : manifestes dans `k8s/`, PostgreSQL persistant sur **NFS** (voir ADR-0007).

## Sécurité

- Authentification JWT (SimpleJWT) + sessions pour l'admin Django.
- RBAC : Opérateur / Approbateur / Administrateur, avec séparation des tâches (un approbateur ne peut pas approuver son propre change control).
- Journal d'audit des événements de change control.
