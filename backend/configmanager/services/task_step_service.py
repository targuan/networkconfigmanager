import logging
from dataclasses import dataclass
from datetime import timedelta

from amqp.exceptions import AMQPError
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from configmanager.drivers.factory import get_driver
from configmanager.models import Task, TaskStep

from .realtime import broadcast_task_status

logger = logging.getLogger(__name__)

_TERMINAL_TASK_STATUSES = {
    Task.Status.COMPLETED,
    Task.Status.FAILED,
    Task.Status.CANCELLED,
    Task.Status.SUPERSEDED,
}
_TERMINAL_STEP_STATUSES = {
    TaskStep.Status.COMPLETED,
    TaskStep.Status.FAILED,
    TaskStep.Status.CANCELLED,
    TaskStep.Status.SKIPPED,
}


class TaskStepError(Exception):
    pass


@dataclass
class StepResult:
    success: bool = True
    message: str = ""


_STEP_HANDLERS = {}


def register_step_handler(name: str):
    def decorator(handler):
        _STEP_HANDLERS[name] = handler
        return handler

    return decorator


@register_step_handler("noop")
def _noop_step(step: TaskStep, payload: dict) -> StepResult:
    return StepResult(message="No-op step completed")


def _with_log(task: Task, message: str) -> str:
    if not message:
        return task.execution_log
    return f"{task.execution_log}\n{message}".strip()


def _schedule_change_control_continuation(change_control_id: int) -> None:
    from configmanager.tasks import continue_change_control_task

    try:
        continue_change_control_task.delay(change_control_id)
    except (OperationalError, ConnectionError, AMQPError, RedisError, TimeoutError) as exc:
        logger.warning("Unable to schedule Change Control #%s continuation: %s", change_control_id, exc)


def _save_task(task: Task, status: str, **fields) -> None:
    task.status = status
    for name, value in fields.items():
        setattr(task, name, value)
    task.save(update_fields=["status", "updated_at", *fields.keys()])
    broadcast_task_status(task)
    if status in _TERMINAL_TASK_STATUSES and task.change_control_id:
        _schedule_change_control_continuation(task.change_control_id)


def _complete_task(task: Task) -> None:
    _save_task(task, Task.Status.COMPLETED, executed_at=timezone.now(), error_message="")


def _fail_task(task: Task, message: str) -> None:
    cancel_task_steps(task)
    task.execution_log = _with_log(task, message)
    _save_task(
        task,
        Task.Status.FAILED,
        executed_at=timezone.now(),
        error_message=message,
        execution_log=task.execution_log,
    )


def _dispatch_step(step: TaskStep, eta=None):
    from configmanager.tasks import execute_task_step_task

    try:
        if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
            if eta is not None and eta > timezone.now():
                return None
            result = execute_task_step_task.delay(step.id)
        else:
            result = execute_task_step_task.apply_async((step.id,), eta=eta)
    except (OperationalError, ConnectionError, AMQPError, RedisError, TimeoutError) as exc:
        logger.warning("Unable to schedule task step #%s: %s", step.id, exc)
        return None

    if result is not None:
        step.celery_task_id = result.id or ""
        step.save(update_fields=["celery_task_id", "updated_at"])
    return result


def _prepare_and_dispatch(step: TaskStep) -> None:
    task = step.task
    now = timezone.now()
    if step.kind == TaskStep.Kind.WAIT:
        if step.status != TaskStep.Status.WAITING:
            step.status = TaskStep.Status.WAITING
            step.started_at = step.started_at or now
            if step.wait_condition == TaskStep.WaitCondition.TIME:
                step.resume_at = now + timedelta(seconds=step.wait_seconds or 0)
            else:
                step.resume_at = now
            step.execution_lease_until = None
            step.save(update_fields=["status", "started_at", "resume_at", "execution_lease_until", "updated_at"])
        _save_task(task, Task.Status.WAITING)
        _dispatch_step(step, eta=step.resume_at)
        return

    if step.status == TaskStep.Status.WAITING and step.resume_at:
        _save_task(task, Task.Status.WAITING)
        _dispatch_step(step, eta=step.resume_at)
        return

    step.status = TaskStep.Status.PENDING
    step.resume_at = now
    step.execution_lease_until = None
    step.save(update_fields=["status", "resume_at", "execution_lease_until", "updated_at"])
    _save_task(task, Task.Status.RUNNING, error_message="")
    _dispatch_step(step)


def _validate_step_data(data: dict, position: int) -> None:
    kind = data.get("kind")
    if kind not in TaskStep.Kind.values:
        raise TaskStepError(f"Invalid kind for step {position}.")
    if kind == TaskStep.Kind.ACTION and not data.get("handler"):
        raise TaskStepError(f"Step {position} requires a handler.")
    if kind == TaskStep.Kind.WAIT:
        condition = data.get("wait_condition")
        if condition not in TaskStep.WaitCondition.values:
            raise TaskStepError(f"Step {position} requires a valid wait condition.")
        if condition == TaskStep.WaitCondition.TIME and not data.get("wait_seconds"):
            raise TaskStepError(f"Step {position} requires a positive wait_seconds value.")


def create_stepped_task(
    *,
    device,
    steps: list[dict],
    kind: str = Task.Kind.CUSTOM,
    description: str = "",
    user=None,
) -> Task:
    if not steps:
        raise TaskStepError("At least one step is required.")
    if kind not in Task.Kind.values:
        raise TaskStepError("Invalid task kind.")
    action = Task.Action.OS_UPGRADE if kind == Task.Kind.OS_UPGRADE else Task.Action.CUSTOM
    with transaction.atomic():
        task = Task.objects.create(
            device=device,
            action=action,
            kind=kind,
            status=Task.Status.PENDING,
            description=description,
            created_by=user,
        )
        for position, data in enumerate(steps, start=1):
            _validate_step_data(data, position)
            TaskStep.objects.create(
                task=task,
                position=position,
                kind=data["kind"],
                handler=data.get("handler", ""),
                payload=data.get("payload") or {},
                wait_condition=data.get("wait_condition", ""),
                wait_seconds=data.get("wait_seconds"),
                probe_interval_seconds=data.get("probe_interval_seconds", 5),
                max_wait_seconds=data.get("max_wait_seconds", 300),
                max_attempts=data.get("max_attempts", 1),
            )
    return task


def start_task_steps(task: Task) -> Task:
    with transaction.atomic():
        locked = Task.objects.select_for_update().select_related("device").get(pk=task.pk)
        if locked.status in _TERMINAL_TASK_STATUSES:
            raise TaskStepError("A terminal task cannot be started.")
        if not locked.steps.exists():
            raise TaskStepError("The task has no steps.")
        if (
            locked.status in (Task.Status.RUNNING, Task.Status.WAITING)
            and locked.steps.filter(status__in=(TaskStep.Status.RUNNING, TaskStep.Status.WAITING)).exists()
        ):
            return locked
        step = locked.steps.exclude(status__in=_TERMINAL_STEP_STATUSES).order_by("position").first()
        if step is None:
            if locked.steps.filter(status=TaskStep.Status.FAILED).exists():
                _fail_task(locked, "The task has failed steps.")
            else:
                _complete_task(locked)
            return locked

    _prepare_and_dispatch(step)
    locked.refresh_from_db()
    return locked


def _complete_step(step: TaskStep, message: str = "", lease=None) -> None:
    with transaction.atomic():
        current = TaskStep.objects.select_for_update().select_related("task__device").get(pk=step.pk)
        if current.status in _TERMINAL_STEP_STATUSES:
            return
        if lease is not None and current.execution_lease_until != lease:
            return
        if current.kind == TaskStep.Kind.ACTION and lease is None:
            return
        if current.task.status in _TERMINAL_TASK_STATUSES:
            current.status = TaskStep.Status.CANCELLED
            current.completed_at = timezone.now()
            current.resume_at = None
            current.execution_lease_until = None
            current.save(update_fields=["status", "completed_at", "resume_at", "execution_lease_until", "updated_at"])
            return
        current.status = TaskStep.Status.COMPLETED
        current.completed_at = timezone.now()
        current.resume_at = None
        current.execution_lease_until = None
        current.last_error = ""
        current.save(
            update_fields=[
                "status",
                "completed_at",
                "resume_at",
                "execution_lease_until",
                "last_error",
                "updated_at",
            ]
        )
        task = current.task

    task.execution_log = _with_log(task, f"Step {current.position} completed. {message}".strip())
    task.save(update_fields=["execution_log", "updated_at"])
    _advance_task(task, current)


def _advance_task(task: Task, current: TaskStep) -> None:
    next_step = task.steps.filter(position__gt=current.position).order_by("position").first()
    while next_step is not None and next_step.status == TaskStep.Status.SKIPPED:
        next_step = task.steps.filter(position__gt=next_step.position).order_by("position").first()
    if next_step is None:
        if task.steps.filter(status=TaskStep.Status.FAILED).exists():
            _fail_task(task, "One or more task steps failed.")
        elif task.steps.exclude(status__in=(TaskStep.Status.COMPLETED, TaskStep.Status.SKIPPED)).exists():
            _fail_task(task, "The task has incomplete steps.")
        else:
            _complete_task(task)
        return
    if next_step.status == TaskStep.Status.FAILED:
        _fail_task(task, next_step.last_error or "A task step failed.")
    elif next_step.status == TaskStep.Status.CANCELLED:
        _fail_task(task, "The task was cancelled.")
    else:
        _prepare_and_dispatch(next_step)


def _fail_step(step: TaskStep, message: str, lease=None) -> None:
    with transaction.atomic():
        current = TaskStep.objects.select_for_update().select_related("task__device").get(pk=step.pk)
        if current.status in _TERMINAL_STEP_STATUSES:
            return
        if lease is not None and current.execution_lease_until != lease:
            return
        if current.task.status in _TERMINAL_TASK_STATUSES:
            return
        current.status = TaskStep.Status.FAILED
        current.last_error = message
        current.completed_at = timezone.now()
        current.resume_at = None
        current.execution_lease_until = None
        current.save(
            update_fields=[
                "status",
                "last_error",
                "completed_at",
                "resume_at",
                "execution_lease_until",
                "updated_at",
            ]
        )
        task = current.task
        cancel_task_steps(task)

    task.execution_log = _with_log(task, f"Step {current.position} failed: {message}")
    _save_task(
        task,
        Task.Status.FAILED,
        executed_at=timezone.now(),
        error_message=message,
        execution_log=task.execution_log,
    )


def _retry_or_fail_step(step: TaskStep, message: str, lease) -> None:
    if step.attempts >= step.max_attempts:
        _fail_step(step, message, lease)
        return
    delay = min(60, 2 ** max(0, step.attempts - 1))
    with transaction.atomic():
        current = TaskStep.objects.select_for_update().select_related("task__device").get(pk=step.pk)
        if current.status in _TERMINAL_STEP_STATUSES or current.execution_lease_until != lease:
            return
        if current.task.status in _TERMINAL_TASK_STATUSES:
            current.status = TaskStep.Status.CANCELLED
            current.completed_at = timezone.now()
            current.resume_at = None
            current.execution_lease_until = None
            current.save(update_fields=["status", "completed_at", "resume_at", "execution_lease_until", "updated_at"])
            return
        current.status = TaskStep.Status.WAITING
        current.resume_at = timezone.now() + timedelta(seconds=delay)
        current.execution_lease_until = None
        current.last_error = message
        current.save(update_fields=["status", "resume_at", "execution_lease_until", "last_error", "updated_at"])
        task = current.task
    task.execution_log = _with_log(task, f"Step {current.position} will be retried: {message}")
    _save_task(task, Task.Status.WAITING, execution_log=task.execution_log)
    _dispatch_step(current, eta=current.resume_at)


def _acquire_step(step: TaskStep, now):
    with transaction.atomic():
        current = TaskStep.objects.select_for_update().select_related("task__device").get(pk=step.pk)
        if current.task.status in _TERMINAL_TASK_STATUSES or current.status in _TERMINAL_STEP_STATUSES:
            return None
        if current.execution_lease_until and current.execution_lease_until > now:
            return None
        current.execution_lease_until = now + timedelta(seconds=getattr(settings, "TASK_STEP_LEASE_SECONDS", 30))
        current.attempts += 1
        current.started_at = current.started_at or now
        current.last_error = ""
        current.resume_at = None
        if current.kind == TaskStep.Kind.ACTION:
            current.status = TaskStep.Status.RUNNING
        current.save(
            update_fields=[
                "status",
                "attempts",
                "started_at",
                "last_error",
                "resume_at",
                "execution_lease_until",
                "updated_at",
            ]
        )
        return current


def _coerce_result(result) -> StepResult:
    if isinstance(result, StepResult):
        return result
    if isinstance(result, dict):
        return StepResult(bool(result.get("success", False)), str(result.get("message", "")))
    return StepResult(bool(result), "" if result else "Step failed")


def _execute_action_step(step: TaskStep) -> dict:
    if step.resume_at and step.resume_at > timezone.now():
        _dispatch_step(step, eta=step.resume_at)
        return {"step_id": step.id, "status": TaskStep.Status.WAITING}
    current = _acquire_step(step, timezone.now())
    if current is None:
        return {"step_id": step.id, "status": "skipped"}
    lease = current.execution_lease_until
    handler = _STEP_HANDLERS.get(current.handler)
    if handler is None:
        message = f"No handler registered for '{current.handler}'."
        _fail_step(current, message, lease)
        return {"step_id": current.id, "status": TaskStep.Status.FAILED}
    try:
        result = _coerce_result(handler(current, current.payload))
    except Exception as exc:
        result = StepResult(False, str(exc))
    if result.success:
        _complete_step(current, result.message, lease)
    else:
        _retry_or_fail_step(current, result.message or "Step failed", lease)
    current.refresh_from_db()
    return {"step_id": current.id, "status": current.status}


def _wait_expired(step: TaskStep, at=None) -> bool:
    if not step.max_wait_seconds or not step.started_at:
        return False
    return (at or timezone.now()) > step.started_at + timedelta(seconds=step.max_wait_seconds)


def _execute_wait_step(step: TaskStep) -> dict:
    now = timezone.now()
    if step.resume_at and step.resume_at > now:
        _dispatch_step(step, eta=step.resume_at)
        return {"step_id": step.id, "status": TaskStep.Status.WAITING}
    if step.wait_condition == TaskStep.WaitCondition.TIME:
        _complete_step(step, "Fixed wait completed")
        step.refresh_from_db()
        return {"step_id": step.id, "status": step.status}
    if _wait_expired(step, now):
        _fail_step(step, f"Timed out waiting for {step.task.device.hostname}.")
        return {"step_id": step.id, "status": TaskStep.Status.FAILED}

    current = _acquire_step(step, now)
    if current is None:
        return {"step_id": step.id, "status": "skipped"}
    lease = current.execution_lease_until
    try:
        response = get_driver(current.task.device).get_running_config()
        success = response.success
        message = response.error or response.message or "Device is unreachable"
    except Exception as exc:
        success = False
        message = str(exc)
    if success:
        _complete_step(current, "Device reachable", lease)
        current.refresh_from_db()
        return {"step_id": current.id, "status": current.status}

    delay = min(60, current.probe_interval_seconds * (2 ** max(0, current.attempts - 1)))
    next_resume = timezone.now() + timedelta(seconds=delay)
    if _wait_expired(current, next_resume):
        _fail_step(current, f"Timed out waiting for {current.task.device.hostname}.", lease)
        return {"step_id": current.id, "status": TaskStep.Status.FAILED}
    with transaction.atomic():
        locked = TaskStep.objects.select_for_update().select_related("task__device").get(pk=current.pk)
        if locked.task.status in _TERMINAL_TASK_STATUSES:
            locked.status = TaskStep.Status.CANCELLED
            locked.completed_at = timezone.now()
            locked.resume_at = None
            locked.execution_lease_until = None
            locked.save(update_fields=["status", "completed_at", "resume_at", "execution_lease_until", "updated_at"])
            return {"step_id": current.id, "status": TaskStep.Status.CANCELLED}
        if locked.status in _TERMINAL_STEP_STATUSES or locked.execution_lease_until != lease:
            return {"step_id": current.id, "status": "skipped"}
        locked.status = TaskStep.Status.WAITING
        locked.resume_at = next_resume
        locked.execution_lease_until = None
        locked.last_error = message
        locked.save(update_fields=["status", "resume_at", "execution_lease_until", "last_error", "updated_at"])
        task = locked.task
    task.execution_log = _with_log(task, f"Step {locked.position} probe failed: {message}")
    _save_task(task, Task.Status.WAITING, execution_log=task.execution_log)
    _dispatch_step(locked, eta=next_resume)
    return {"step_id": locked.id, "status": TaskStep.Status.WAITING}


def execute_task_step(step_id: int) -> dict:
    try:
        step = TaskStep.objects.select_related("task__device").get(pk=step_id)
    except TaskStep.DoesNotExist:
        return {"step_id": step_id, "status": "not_found"}
    if step.task.status in _TERMINAL_TASK_STATUSES:
        if step.status not in _TERMINAL_STEP_STATUSES:
            step.status = TaskStep.Status.CANCELLED
            step.completed_at = timezone.now()
            step.resume_at = None
            step.execution_lease_until = None
            step.save(update_fields=["status", "completed_at", "resume_at", "execution_lease_until", "updated_at"])
        return {"step_id": step.id, "status": step.task.status}
    if step.status in _TERMINAL_STEP_STATUSES:
        return {"step_id": step.id, "status": step.status}
    if step.kind == TaskStep.Kind.WAIT:
        return _execute_wait_step(step)
    return _execute_action_step(step)


def reconcile_due_steps(now=None) -> dict:
    now = now or timezone.now()
    scheduled = 0
    due_steps = (
        TaskStep.objects.filter(
            Q(status=TaskStep.Status.WAITING) | Q(status=TaskStep.Status.PENDING, resume_at__isnull=False),
            resume_at__lte=now,
        )
        .exclude(task__status__in=_TERMINAL_TASK_STATUSES)
        .select_related("task__device")
    )
    for step in due_steps:
        result = _dispatch_step(step)
        if result is not None:
            scheduled += 1

    recovered = 0
    stale_steps = (
        TaskStep.objects.filter(status=TaskStep.Status.RUNNING)
        .filter(Q(execution_lease_until__lte=now) | Q(execution_lease_until__isnull=True))
        .exclude(task__status__in=_TERMINAL_TASK_STATUSES)
        .select_related("task__device")
    )
    for step in stale_steps:
        with transaction.atomic():
            current = TaskStep.objects.select_for_update().select_related("task__device").get(pk=step.pk)
            if current.status != TaskStep.Status.RUNNING:
                continue
            if current.execution_lease_until and current.execution_lease_until > now:
                continue
            current.status = TaskStep.Status.WAITING
            current.execution_lease_until = None
            current.resume_at = now
            current.save(update_fields=["status", "execution_lease_until", "resume_at", "updated_at"])
        _save_task(current.task, Task.Status.WAITING)
        _dispatch_step(current)
        recovered += 1
    return {"scheduled": scheduled, "recovered": recovered}


def cancel_task_steps(task: Task) -> None:
    now = timezone.now()
    task.steps.exclude(status__in=_TERMINAL_STEP_STATUSES).update(
        status=TaskStep.Status.CANCELLED,
        completed_at=now,
        resume_at=None,
        execution_lease_until=None,
        updated_at=now,
    )


def reset_task_steps_for_retry(task: Task) -> None:
    task.steps.exclude(status__in=(TaskStep.Status.COMPLETED, TaskStep.Status.SKIPPED)).update(
        status=TaskStep.Status.PENDING,
        attempts=0,
        resume_at=None,
        execution_lease_until=None,
        celery_task_id="",
        last_error="",
        started_at=None,
        completed_at=None,
        updated_at=timezone.now(),
    )
