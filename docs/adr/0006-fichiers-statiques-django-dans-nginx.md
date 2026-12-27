# ADR-0006 : Fichiers statiques Django servis par le nginx frontend

- **Statut :** Accepté
- **Date :** 2026-12 (PR #3)

## Contexte

L'admin Django a besoin de fichiers statiques (CSS, JS, images) sous `/static/`. Auparavant, nginx proxifiait `/static/` vers le backend, ce qui ajoutait une dépendance inutile et chargeait Daphne.

## Décision

- Le build de l'image **frontend** passe par la racine du dépôt et inclut un stage `backend-static` qui installe les dépendances Python et lance `collectstatic` (mode SQLite).
- Les fichiers collectés sont copiés dans l'image nginx (`/usr/share/nginx/static`).
- nginx sert `/static/` directement via `alias`, sans proxy vers le backend.
- Les proxys `/api/`, `/admin/` et `/ws/` vers le backend sont inchangés.

## Conséquences

- Le contexte de build du frontend est la racine du dépôt (Dockerfile, `docker-compose.yml`, workflow CI).
- Les statics sont figés à la version de l'image frontend : ils sont reconstruits à chaque build de l'image.
- Le backend continue de lancer `collectstatic` au démarrage pour son usage interne (whitenoise).
