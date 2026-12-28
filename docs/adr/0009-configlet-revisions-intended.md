# ADR-0009: Configlet revisions, intended configuration and promotion-driven push

- **Status:** Accepted
- **Date:** 2026-12

## Context

The previous configlet model conflated editing and deployment: updating a configlet's content automatically created a revision AND a push task on associated devices, and assigning a configlet to a device also created a task. Users had no way to prepare a new revision and review its diff before deploying it.

## Decision

- A configlet owns a `intended_revision` foreign key: exactly one revision is the **intended configuration** at any time. The initial revision is intended at creation; migration `0008` sets intended = latest revision to preserve existing behavior.
- `POST /api/configlets/{id}/revisions/` creates a new revision (content + comment) **without** creating any task and without changing the intended revision. `PATCH /api/configlets/{id}/` now accepts metadata only and rejects `content`.
- `POST /api/configlets/{id}/promote-revision/` promotes a revision to intended: it updates each associated device's `intended_config`/compliance status and **creates the push task** per associated device. Without an associated device, the intended revision is simply recorded.
- Assigning/unassigning a configlet on a device (`assign-configlet`) is now **linkage only**, no task is created.
- Each `Task` references the exact promoted revision (`configlet_revision` FK) in addition to the denormalized `configlet_version`.
- `GET /api/configlets/{id}/revisions/diff/?revision=<id>&compare=running|<revision_id>` computes a diff of a revision against the associated device running config or another revision (unified + side-by-side rows), surfaced in the configlet UI.

## Consequences

- Preparation and deployment are decoupled: revisions can be drafted and compared freely; only promotion pushes.
- Device compliance (`intended_config`, `in_sync`/`out_of_sync`) is computed against the intended revision, not the latest one.
- Existing databases keep their behavior through the data migration (intended = latest revision).
- Change Control workflows are unchanged: they consume the tasks created by promotion.
