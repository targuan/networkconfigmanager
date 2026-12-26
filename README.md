# NetCVP — Network Config Manager

Réplique inspirée d'**Arista CloudVision** pour gérer la configuration d'équipements réseau **Arista EOS**, **Cisco IOS** et **Cisco IOS XE**.

## Fonctionnalités

- **Inventaire d'équipements** (EOS, IOS, IOS XE) avec **mode hybride** :
  - **Simulateur intégré** : permet de tester l'intégralité du workflow sans équipements physiques (génère des transcripts CLI EOS/IOS/IOS XE réalistes et met à jour la `running-config`).
  - **Drivers réels** : **SSH via Netmiko** (EOS, IOS, IOS XE) et **Arista eAPI (JSON-RPC)**.
- **Configlets** (1 configlet principal par équipement) :
  - Éditeur CLI monospace, ciblage par plateforme (`EOS`, `IOS`, `IOS XE`, `Multi-plateforme`).
  - **Versionnement & historique complet des révisions**.
- **Génération automatique de Tâches & Diffs** :
  - Associer/modifier un configlet sur un équipement ou mettre à jour le contenu d'un configlet crée automatiquement une **Tâche** (en remplaçant les anciennes tâches `pending` obsolètes).
  - Visualiseur de **Diff côte à côte et unifié** (`+ajout` / `-suppression`).
  - Rafraîchissement du diff depuis la `running-config` active et création de **tâche de rollback** depuis une tâche exécutée.
- **Change Controls & Approbation** :
  - Regroupement des tâches dans un Change Control (`Brouillon` → `En attente d'approbation` → `Approuvé` → `Exécuté`).
  - Revue obligatoire des diffs (case de validation explicite + commentaire obligatoire en cas de rejet).
  - **Exécution impossible tant que le Change Control n'est pas approuvé**.
  - Journal d'audit complet des événements.
- **Authentification locale & RBAC** (séparation des tâches) :
  - `Opérateur` : gère équipements, configlets, tâches et soumet les Change Controls.
  - `Approbateur` : revoit les diffs, approuve/rejette et exécute les Change Controls (ne peut pas approuver son propre Change Control).
  - `Administrateur` : accès complet.

## Stack technique

- **Backend** : Python 3.12 · Django 6.0 · Django REST Framework 3.17 · SimpleJWT · Celery 5 · **Django Channels 4 + Daphne (ASGI / WebSockets)** · Redis 7 · PostgreSQL 16 · Netmiko · Requests (eAPI)
- **Frontend** : Angular 21 · **VMware Clarity Design System** (`@clr/angular` 18.6, `@clr/ui` 18.6)
- **Déploiement** : Docker Compose (PostgreSQL, Redis, Daphne ASGI, Celery Worker, Nginx)

## Démarrage rapide (Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

- Interface Web (Angular + Clarity) : http://localhost:8080
- API Django REST : http://localhost:8000/api/
- Admin Django : http://localhost:8000/admin/

### Comptes de démonstration (créés automatiquement au démarrage)

| Rôle | Identifiant | Mot de passe |
| --- | --- | --- |
| Opérateur | `operateur` | `operateur123` |
| Approbateur | `approbateur` | `approbateur123` |
| Administrateur | `admin` | `admin123` |

## Développement local

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Mode SQLite rapide (sans PostgreSQL local) :
export DJANGO_USE_SQLITE=1
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### Tests backend

```bash
cd backend
DJANGO_USE_SQLITE=1 python manage.py test configmanager -v 2
```

### Frontend

```bash
cd frontend
npm install
npm start   # proxy /api -> http://localhost:8000
```

## Astuce simulateur

Pour tester la gestion d'erreur lors de l'exécution d'un Change Control en mode simulé, ajoutez la ligne `__SIMULATE_ERROR__` dans un configlet : le simulateur annulera la session et le Change Control passera au statut **Exécuté avec erreurs**.

## API principale

- `POST /api/auth/token/` — Authentification JWT
- `GET /api/dashboard/stats/` — Indicateurs tableau de bord
- `GET/POST /api/devices/` — Inventaire des équipements
- `POST /api/devices/{id}/assign-configlet/` — Associe un configlet et crée une tâche
- `POST /api/devices/{id}/test-connection/` — Teste la connexion via le driver
- `POST /api/devices/{id}/sync-running-config/` — Récupère la `running-config` (`?async=1` pour exécuter via Celery)
- `GET /api/devices/{id}/diff/` — Diff en direct (`running` vs `intended`)
- `GET/POST/PATCH /api/configlets/` — Gestion des configlets (génère des tâches sur mise à jour)
- `GET /api/configlets/{id}/revisions/` — Historique des révisions
- `GET /api/tasks/` — Liste des tâches
- `GET /api/tasks/{id}/` — Détail et diff structuré côte à côte / unifié
- `POST /api/tasks/{id}/refresh-diff/` — Recalcule le diff (`?async=1` pour exécuter via Celery)
- `POST /api/tasks/{id}/rollback/` — Crée une tâche de rollback
- `GET/POST /api/change-controls/` — Gestion des Change Controls
- `POST /api/change-controls/{id}/submit/` — Soumet pour approbation
- `POST /api/change-controls/{id}/approve/` — Approuve après revue des diffs
- `POST /api/change-controls/{id}/reject/` — Rejette et libère les tâches
- `POST /api/change-controls/{id}/execute/` — Met en file Celery l'exécution d'un Change Control approuvé (`202 Accepted`)
- `GET /api/jobs/{task_id}/` — Statut et résultat d'un job Celery
