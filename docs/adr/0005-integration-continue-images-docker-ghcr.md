# ADR-0005 : Intégration continue — images Docker sur GHCR

- **Statut :** Accepté
- **Date :** 2026-12 (PR #2)

## Contexte

Il faut construire et distribuer les images Docker du backend et du frontend à chaque évolution du code.

## Décision

Un workflow GitHub Actions (`.github/workflows/docker-publish.yml`) :

- se déclenche sur push sur `main`, tags `v*`, et pull requests vers `main` ;
- build les images **backend** (`backend/Dockerfile`) et **frontend** (`frontend/Dockerfile`) avec Docker Buildx ;
- publie sur **GitHub Container Registry** : `ghcr.io/targuan/networkconfigmanager-backend` et `ghcr.io/targuan/networkconfigmanager-frontend` ;
- tague par branche, tag Git, SHA (préfixe `sha-`) et `latest` sur la branche par défaut ;
- utilise le cache GitHub Actions pour accélérer les builds ;
- ne pousse pas les images sur les pull requests (validation uniquement).

## Conséquences

- Les déploiements (Compose, Kubernetes) consomment les images GHCR.
- Les packages GHCR doivent être accessibles (public ou secret de pull image).
