# AGENTS.md — Instructions pour agents de coding

Ce fichier guide les agents de coding (Vibe, Copilot, etc.) qui contribuent à **NetCM — Network Config Manager**.

NetCM est une réplique inspirée d'Arista CloudVision pour gérer la configuration d'équipements réseau **Arista EOS**, **Cisco IOS** et **Cisco IOS XE** : inventaire, configlets versionnés, génération de tâches/diffs, change controls avec approbation RBAC, et temps réel via WebSockets.

## Structure du dépôt

```
backend/                  Application Django 6.0 (API REST, admin, ASGI/Daphne, Celery)
  configmanager/          Module métier principal (modèles, vues, services, drivers, consumers)
  ncm_project/            Configuration projet (settings, urls, asgi, celery)
frontend/                 Application Angular 21 + VMware Clarity
  src/app/                Composants, services et modèles TypeScript
  nginx.conf              Sert le frontend, proxifie /api/, /admin/, /ws/ vers backend
k8s/                      Manifestes de déploiement Kubernetes (PostgreSQL sur NFS)
.github/workflows/        CI : build et publication des images Docker sur GHCR
docs/                     Architecture et ADR (docs/adr/)
.agents/skills/           Skills pour agents de coding
.github/agents/           Définitions d'agents personnalisés
```

## Stack technique

- **Backend** : Python 3.12, Django 6.0, Django REST Framework 3.17, SimpleJWT, Celery 5, Django Channels 4 + Daphne (ASGI/WebSockets), Redis 7, PostgreSQL 16, Netmiko, Requests
- **Frontend** : Angular 21, VMware Clarity (`@clr/angular` 18.6), RxJS, WebSockets natifs
- **DevOps** : Docker Compose, images Docker publiées sur GHCR, Kubernetes (PostgreSQL sur NFS)

## Commandes essentielles

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Mode SQLite pour le développement local et les tests (pas de PostgreSQL requis)
export DJANGO_USE_SQLITE=1

python manage.py migrate
python manage.py seed_demo        # comptes de démo (operateur/approbateur/admin)
python manage.py runserver

# Tests (13 tests dans configmanager/tests.py)
python manage.py test configmanager -v 2

# Lint & format (Ruff, configuration dans backend/pyproject.toml)
ruff check .
ruff format .
```

### Frontend

```bash
cd frontend
npm install
npm start          # ng serve avec proxy /api -> http://localhost:8000
npm run build      # build de production
npm test           # tests unitaires (Vitest via @angular/build:unit-test)
npm run lint       # ESLint (angular-eslint)
npm run format:check # Prettier --check
```

### Docker Compose (stack complète)

```bash
cp .env.example .env
docker compose up --build
```

### Kubernetes

```bash
# Adapter d'abord k8s/secret.yaml, k8s/nfs.yaml et le domaine dans k8s/ingress.yaml
kubectl apply -k k8s/
```

## Conventions de contribution

- **Lint & format en place** : Ruff pour le backend (`backend/pyproject.toml`), ESLint (angular-eslint) et Prettier pour le frontend. Exécuter les checks avant de committer ; la CI les exécute aussi.
- Les règles ESLint d'accessibilité et de style (`prefer-inject`, labels associés, navigation clavier) sont en `error` : ne pas les désactiver ni les repasser en warning.
- Les tests backend utilisent Django `TestCase` + DRF `APIClient`, avec `CELERY_TASK_ALWAYS_EAGER=True` et une channel layer en mémoire (`override_settings`). Suivre ce pattern pour tout nouveau test.
- Les tests frontend utilisent Vitest avec des specs `.spec.ts` à côté des services testés.
- **Pagination API** : les endpoints `list` DRF sont paginés (`PageNumberPagination`, 50 éléments par page). Les réponses sont de la forme `{count, next, previous, results}` ; le frontend utilise le composant `app-pagination` et passe les filtres (`search`, `platform`, `status`, `page`) au serveur.
- Écrire les commits et les PR en français si le dépôt l'exige ; des messages de commit courts et descriptifs sont attendus.
- Tout changement de modèle Django exige une migration (`python manage.py makemigrations`).
- Ouvrir une PR avec une description claire (Summary / Verification) et faire passer le CI avant de demander la revue.

## Points d'attention métier

- **RBAC strict** : `OPERATOR`, `APPROVER`, `ADMIN`. Un approbateur ne peut pas approuver son propre change control. Ne pas affaiblir ces permissions.
- **Change Controls** : l'exécution est impossible tant que le change control n'est pas approuvé ; un rejet exige un commentaire.
- **Mode simulateur** : les équipements en mode `SIMULATED` ne touchent aucun équipement réel. La ligne `__SIMULATE_ERROR__` dans un configlet simule une erreur d'exécution.
- **Migrations au démarrage** : le entrypoint du backend lance `migrate` et `collectstatic` sauf si `RUN_MIGRATIONS=false` (worker Celery). En production, `AUTO_SEED_DEMO=false`.
- **Détection proactive de dérive** : le service `celery_beat` planifie `configmanager.detect_drift` (intervalle via `DRIFT_DETECTION_INTERVAL_SECONDS`, défaut 900s) qui resynchronise les équipements en mode réel et alerte sur les nouvelles dérives (metric `ncm_drifts_detected_total`).
- **Archive des running-configs** : chaque synchronisation crée un `RunningConfigSnapshot` ; l'endpoint `/api/devices/{id}/config-history/` liste les snapshots et compare un snapshot avec la running-config actuelle.
- **Fichiers statiques Django** (admin) : collectés au build de l'image frontend et servis par nginx via `/static/` (alias). Ne pas les proxifier vers le backend.
- **WebSockets** : le frontend nginx proxifie `/ws/` vers le backend Daphne avec support Upgrade ; toute modification de ce chemin doit préserver la gestion des upgrades.
- **Secrets** : ne jamais committer de vraies valeurs de secrets (mots de passe, clés Django). Utiliser les templates de `k8s/secret.yaml` ou un gestionnaire de secrets.

## Ressources

- [docs/architecture.md](docs/architecture.md) — description détaillée de l'architecture
- [docs/adr/](docs/adr/) — decisions d'architecture (ADR)
- [CONTRIBUTING.md](CONTRIBUTING.md) — processus de contribution
- Skills disponibles dans [.agents/skills/](.agents/skills/) et agents personnalisés dans [.github/agents/](.github/agents/)
