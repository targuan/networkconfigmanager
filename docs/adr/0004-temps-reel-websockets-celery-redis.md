# ADR-0004 : Temps réel — WebSockets, Celery et Redis

- **Statut :** Accepté
- **Date :** 2026-12 (PR #1)

## Contexte

Les exécutions de configuration sont longues et l'utilisateur doit suivre les logs et statuts en direct, sans rechargement.

## Décision

- **Django Channels 4 + Daphne (ASGI)** pour servir les WebSockets `/ws/`.
- **Celery 5** pour les tâches longues (exécution des change controls), avec un worker dédié (`RUN_MIGRATIONS=false`).
- **Redis 7** comme broker Celery et channel layer Channels.
- Le frontend nginx proxifie `/ws/` vers Daphne avec support de l'Upgrade WebSocket.

## Conséquences

- Le backend doit être servi en ASGI (Daphne), pas en WSGI gunicorn pur.
- Redis est indispensable en déploiement ; sans lui, les tests utilisent une channel layer en mémoire et `CELERY_TASK_ALWAYS_EAGER`.
- Redis non persistant : les files d'attente sont perdues en cas de redémarrage (acceptable pour ce cas d'usage).
