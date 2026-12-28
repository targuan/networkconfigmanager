# ADR-0001: Global architecture

- **Status:** Accepted
- **Date:** 2026-12

## Context

NetCM must centrally manage the configuration of Arista EOS, Cisco IOS and Cisco IOS XE network devices, inspired by Arista CloudVision: inventory, versioned configlets, task generation, diffs and an approval workflow.

## Decision

Modular monolithic application with:

- a **Django 6.0 backend** (REST API + admin + ASGI) in `backend/` ;
- an **Angular 21 + Clarity frontend** served by nginx in `frontend/` ;
- **PostgreSQL** as database, **Redis** for Celery and Channels.

The single `configmanager` business module contains models, network drivers, services and consumers.

## Consequences

- Simplicity of development and deployment (single Docker Compose).
- The frontend nginx concentrates routing (`/api/`, `/admin/`, `/ws/`, `/static/`), which simplifies the Kubernetes ingress.
- A finer frontend/backend separation can be considered if load justifies it.
