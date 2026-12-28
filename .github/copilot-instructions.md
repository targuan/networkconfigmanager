# GitHub Copilot instructions

This repository is documented for coding agents. Read these first:

1. [AGENTS.md](../AGENTS.md) — overview, commands, conventions and business attention points.
2. [docs/architecture.md](../docs/architecture.md) — detailed architecture.
3. [docs/adr/](../docs/adr/) — architecture decisions (ADR).

Skills available in [.agents/skills/](../.agents/skills/) and custom agents in [.github/agents/](agents/).

General rules:

- Never commit secrets.
- Backend: run tests with `DJANGO_USE_SQLITE=1 python manage.py test configmanager -v 2`.
- Frontend: validate with `npm run build` and `npx ng test`.
- Preserve RBAC and change control invariants.
- Source code, comments and documentation are written in English; UI texts use the i18n keys in `frontend/public/assets/i18n/`.
