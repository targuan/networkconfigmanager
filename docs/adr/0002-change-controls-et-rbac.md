# ADR-0002: Change Controls and RBAC

- **Status:** Accepted
- **Date:** 2026-12

## Context

Modifying network device configuration has a direct impact on production. A strict approval chain and role-based permissions are required.

## Decision

- **Three roles**: `OPERATOR` (device, configlet and task management; change control submission), `APPROVER` (diff review, approval, rejection, execution), `ADMIN` (full access).
- A **Change Control** groups tasks and follows the `Draft → Pending approval → Approved → Executed` cycle.
- **Approvers may approve their own Change Control**; the Approver or Administrator role remains mandatory.
- Unexecuted Change Controls can return to draft or review. Running-config drift after approval invalidates the approval and requires revalidation.
- **Mandatory diff review**: explicit validation checkbox; a rejection requires a comment.
- **Execution impossible** while the change control is not approved.
- **Complete audit log** of events.

## Consequences

- Any change to the approval workflow must preserve these invariants and be covered by tests (`configmanager/tests.py`).
- Permissions are implemented in `configmanager/permissions.py` and the services.
