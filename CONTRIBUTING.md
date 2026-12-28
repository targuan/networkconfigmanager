# Contributing — Contribution guide

Thanks for contributing to NetCM! This document describes the contribution process.

## Prerequisites

- Python 3.12+, Node.js 22+, Docker and Docker Compose
- A GitHub account with write access to the repository

## Process

1. **Fork/clone** the repository and create a branch from `main`:
   ```bash
   git checkout -b my-feature
   ```
2. **Develop** following [AGENTS.md](AGENTS.md) and [docs/architecture.md](docs/architecture.md).
3. **Test**:
   - Backend: `cd backend && DJANGO_USE_SQLITE=1 python manage.py test configmanager -v 2`
   - Frontend: `cd frontend && npm run build`
   - Full stack: `docker compose up --build`
4. **Commit** with a descriptive message, then push your branch.
5. **Open a pull request** against `main` with:
   - a descriptive title;
   - a **Summary** section (what changes and why);
   - a **Verification** section (commands or checks run).
6. Wait for review and make the CI checks pass (Docker image build).

## Reporting a bug or proposing a feature

Open an issue with:

- a clear description of the problem or feature;
- reproduction steps (for a bug);
- the expected behavior.

## Questions?

First check [docs/architecture.md](docs/architecture.md) and the ADRs in [docs/adr/](docs/adr/).
