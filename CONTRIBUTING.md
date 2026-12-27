# Contributing — Guide de contribution

Merci de contribuer à NetCVP ! Ce document décrit le processus de contribution.

## Prérequis

- Python 3.12+, Node.js 22+, Docker et Docker Compose
- Un compte GitHub avec accès en écriture au dépôt

## Processus

1. **Fork/clone** le dépôt et créez une branche depuis `main` :
   ```bash
   git checkout -b ma-feature
   ```
2. **Développez** en suivant [AGENTS.md](AGENTS.md) et [docs/architecture.md](docs/architecture.md).
3. **Testez** :
   - Backend : `cd backend && DJANGO_USE_SQLITE=1 python manage.py test configmanager -v 2`
   - Frontend : `cd frontend && npm run build`
   - Stack complète : `docker compose up --build`
4. **Committez** avec un message descriptif, puis pushez votre branche.
5. **Ouvrez une pull request** vers `main` avec :
   - un titre descriptif ;
   - une section **Summary** (ce qui change et pourquoi) ;
   - une section **Verification** (commandes ou checks exécutés).
6. Attendez la revue et faites passer les checks CI (build des images Docker).

## Signaler un bug ou proposer une fonctionnalité

Ouvrez une issue avec :

- une description claire du problème ou de la fonctionnalité ;
- les étapes de reproduction (pour un bug) ;
- le comportement attendu.

## Questions ?

Consultez d'abord [docs/architecture.md](docs/architecture.md) et les ADR dans [docs/adr/](docs/adr/).
