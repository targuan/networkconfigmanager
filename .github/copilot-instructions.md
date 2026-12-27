# Instructions GitHub Copilot

Ce dépôt est documenté pour les agents de coding. Lis en priorité :

1. [AGENTS.md](../AGENTS.md) — vue d'ensemble, commandes, conventions et points d'attention métier.
2. [docs/architecture.md](../docs/architecture.md) — architecture détaillée.
3. [docs/adr/](../docs/adr/) — décisions d'architecture (ADR).

Skills disponibles dans [.agents/skills/](../.agents/skills/) et agents personnalisés dans [.github/agents/](agents/).

Règles générales :

- Ne jamais committer de secrets.
- Backend : lancer les tests avec `DJANGO_USE_SQLITE=1 python manage.py test configmanager -v 2`.
- Frontend : valider avec `npm run build`.
- Préserver la RBAC et les invariants des change controls.
