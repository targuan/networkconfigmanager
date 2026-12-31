# ADR-0008: Multi-role users and admin user management

- **Status:** Accepted
- **Date:** 2026-12

## Context

Users need more flexibility than a single role per account (e.g. an operator who also approves change controls). User account administration (creation, roles, activation, password) must be available in the application, restricted to administrators.

## Decision

- A dedicated `Role` model (`operator`, `approver`, `admin`) and a many-to-many `User.roles` field replace the single `User.role` char field. Migration `0007` preserves existing assignments.
- Permissions are the **union** of assigned roles: `can_edit_config` (operator or admin), `can_approve_cc` (approver or admin), `is_admin` (admin). Superusers always pass role checks.
- Self-approval is allowed when the user has the Approver or Administrator role; no separate approver is required.
- New **Users** page (admin only, route guard + `IsAdminRole` API permission): list with server-side pagination/search, create account, edit roles, activate/deactivate, reset password. Account deletion is not allowed through the API.
- New read-only **Roles** API (`/api/roles/`) for admins to populate role selectors.

## Consequences

- Existing databases keep their role assignments through the data migration.
- Admins can grant several roles to a user; revoking one role only removes the associated permissions.
- The Django admin also exposes roles (`RoleAdmin`) and the user form uses the many-to-many widget.
