# ADR-0011: Task subtasks with non-blocking waits and scheduled resume

- **Status:** Proposed
- **Date:** 2027-01

## Context

The current `Task` model represents one configuration operation, and a Change Control executes its tasks inside one Celery job. Parallel execution uses threads inside that job. An operation such as an OS upgrade can include a reboot during which the device is unreachable; sleeping in the worker would occupy a worker or thread and prevent other work from running.

The execution model must support multiple task kinds and ordered subtasks with both fixed delays and device-dependent waits, while preserving the existing approval, ordering, cancellation and recovery guarantees.

## Decision

### Execution model

- A `Task` remains the parent unit used by Change Controls for membership, approval and ordering. It gains a task kind so different operations can be represented.
- Execution is decomposed into persisted, ordered `TaskStep` records (working name), each with its own kind, status, position and scheduling metadata.
- Existing configuration tasks retain their current execution path; stepped execution is opt-in for new tasks.
- A parent task is `RUNNING` while a step is executing and `WAITING` while one of its steps is waiting. Terminal parent status is derived from its steps.

### States and waits

- Steps use explicit states: `PENDING`, `RUNNING`, `WAITING`, `COMPLETED`, `FAILED`, `CANCELLED` and `SKIPPED`.
- A timed wait persists `resume_at`; a device-dependent wait persists the condition being polled and the next probe time.
- Waiting is not a terminal state and must not be treated as a stale execution.
- Retries use bounded attempts and backoff. Cancellation and timeout policies are defined per task kind.

### Worker and scheduler

- A Celery invocation handles only work that is ready to run and returns immediately after scheduling the next step. Workers never sleep while waiting for a reboot or another device condition.
- Timed resumes use Celery ETA/countdown messages. Device-return waits use short probe jobs with backoff, not an open connection or a blocking loop.
- Celery Beat periodically scans persisted steps whose `resume_at` is due and reconciles stale running leases. The database is the source of truth, so a lost broker message can be recovered.
- Scheduling occurs after the surrounding database transaction; execution takes a short database lease and re-checks the expected state so duplicate messages or retries are idempotent.

### Change Control semantics

- Releasing a worker does not release ordering. In a `sequential` Change Control, later tasks remain pending until the current parent task reaches a terminal state.
- In a `parallel` Change Control, independent devices can continue while another device waits. Tasks targeting the same device remain serialized.
- A waiting task can be cancelled with its Change Control. A scheduled resume re-checks cancellation and becomes a no-op when the task is no longer eligible.

### API, events and UI

- The API exposes the task kind, ordered steps, step statuses and next resume time. `POST /api/tasks/stepped/` creates a standalone stepped task and optionally starts it.
- Step transitions and logs use the existing WebSocket/event mechanism.
- The UI will show the step timeline and waiting state; detailed interaction design is deferred to the implementation PR.

## Example

An OS upgrade is represented as:

```text
download_os → set_boot_variable → request_reboot
→ wait_device_reachable → verify_compliance
```

After `request_reboot`, the parent enters `WAITING`. Probe jobs are scheduled with backoff, the worker is released, and other eligible tasks can execute. When the device responds, `verify_compliance` runs and the parent completes or fails according to the verification result.

## Consequences

- Requires model migrations, a step execution service and scheduler/reconciliation tests in addition to the existing Change Control tests.
- Celery Beat is required for due-step scanning and recovery; Redis remains the broker, while PostgreSQL retains the durable wait state.
- Existing single-step tasks and current sequential/parallel ordering remain compatible.
- The MVP intentionally rejects stepped tasks inside a Change Control; that integration is a follow-up.
- The exact task-kind catalog, maximum wait/probe policy and OS image storage remain implementation decisions.

## Open questions

- Should a sequential Change Control be allowed to continue with later tasks while one task is waiting? This ADR recommends preserving the current ordering invariant.
- What are the supported task kinds, maximum wait duration and device-reachability probe policy?
