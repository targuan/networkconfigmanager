# ADR-0002: Change Controls and RBAC

- **Status:** Accepted
- **Date:** 2026-12

## Context

Modifying network device configuration has a direct impact on production. A strict approval chain and role separation are required.

## Decision

- **Three roles**: `OPERATOR` (device, configlet and task management; change control submission), `APPROVER` (diff review, approval, rejection, execution), `ADMIN` (full access).
- A **Change Control** groups tasks and follows the `Draft → Pending approval → Approved → Executed` cycle.
- **Approvers cannot approve their own change control** (separation of duties).
- **Mandatory diff review**: explicit validation checkbox; a rejection requires a comment.
- **Execution impossible** while the change control is not approved.
- **Complete audit log** of events.

## Consequences

- Any change to the approval workflow must preserve these invariants and be covered by tests (`configmanager/tests.py`).
- Permissions are implemented in `configmanager/permissions.py` and the services.
