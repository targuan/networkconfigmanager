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

- The API exposes the task kind, ordered steps, step statuses and next resume time. `POST /api/tasks/stepped/` creates a stepped task, optionally starts it, and the task can then be added to a Change Control. `POST /api/tasks/os-upgrade/` creates the concrete five-step upgrade workflow.
- Step transitions and logs use the existing WebSocket/event mechanism.
- The UI shows the step timeline, waiting state, errors and next resume time on task and Change Control detail pages.

## Example

An OS upgrade is represented as:

```text
download_os → set_boot_variable → request_reboot
→ wait_device_reachable → verify_compliance
```

After `request_reboot`, the parent enters `WAITING`. Probe jobs are scheduled with backoff, the worker is released, and other eligible tasks can execute. When the device responds, `verify_compliance` runs and the parent completes or fails according to the verification result.

The concrete `os_upgrade` task uses the `download_os`, `set_boot_variable`, `request_reboot` and `verify_compliance` handlers around the device-return wait. The reboot result supplies an initial `wait_seconds` delay before the first probe (5 seconds in the simulator and 30 seconds for real drivers), preventing an immediate probe from accepting the old OS version while the device is still responding before reload. The simulator persists the pending reboot state; Netmiko, Arista eAPI and Napalm implementations issue the corresponding device commands. Real-driver operations are covered by mocked tests, not by a physical-device upgrade in the test suite.

## Consequences

- Requires model migrations, a step execution service and scheduler/reconciliation tests in addition to the existing Change Control tests.
- Celery Beat is required for due-step scanning and recovery; Redis remains the broker, while PostgreSQL retains the durable wait state.
- Existing single-step tasks and current sequential/parallel ordering remain compatible.
- Stepped tasks can be included in a Change Control. Terminal stepped tasks schedule a continuation job; Beat reconciliation recovers a lost continuation message without occupying a worker during waits.
- The exact task-kind catalog, maximum wait/probe policy and OS image storage remain implementation decisions.

## Open questions

- What are the supported task kinds, maximum wait duration and device-reachability probe policy?
