# ADR-0005: Continuous integration — Docker images on GHCR

- **Status:** Accepted
- **Date:** 2026-12 (PR #2)

## Context

Backend and frontend Docker images must be built and distributed with every code change.

## Decision

A GitHub Actions workflow (`.github/workflows/docker-publish.yml`):

- triggers on push to `main`, `v*` tags, and pull requests to `main` ;
- builds **backend** (`backend/Dockerfile`) and **frontend** (`frontend/Dockerfile`) images with Docker Buildx ;
- publishes to **GitHub Container Registry**: `ghcr.io/targuan/networkconfigmanager-backend` and `ghcr.io/targuan/networkconfigmanager-frontend` ;
- tags by branch, Git tag, SHA (`sha-` prefix) and `latest` on the default branch ;
- uses GitHub Actions cache to speed up builds ;
- does not push images on pull requests (validation only).

## Consequences

- Deployments (Compose, Kubernetes) consume GHCR images.
- GHCR packages must be accessible (public or image pull secret).
