import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from amqp.exceptions import AMQPError
from celery.exceptions import SoftTimeLimitExceeded, TimeLimitExceeded
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from ncm_project.celery import app as celery_app
from configmanager.drivers.factory import get_driver
from configmanager.models import (
    ChangeControl,
    ChangeControlEvent,
    Device,
    Task,
)

from .diff_engine import compute_diff
from .realtime import broadcast_cc_status, broadcast_task_log, broadcast_task_status
from .task_service import update_device_sync_status


logger = logging.getLogger(__name__)

_TERMINAL_TASK_STATUSES = (
    Task.Status.COMPLETED,
    Task.Status.FAILED,
    Task.Status.CANCELLED,
    Task.Status.SUPERSEDED,
)


class ChangeControlError(Exception):
    """Domain error raised for invalid Change Control transitions or policies."""


class ChangeControlUnavailableError(ChangeControlError):
    """Raised when an execution cannot be queued because Celery is unavailable."""


def _running_config_hash(config: str) -> str:
    return hashlib.sha256((config or "").encode("utf-8")).hexdigest()


def _log_event(cc: ChangeControl, event_type: str, message: str, actor=None) -> None:
    ChangeControlEvent.objects.create(
        change_control=cc,
        event_type=event_type,
        message=message,
        actor=actor,
    )


def _revoke_celery_task(task_id: str, terminate: bool = False) -> bool:
    if not task_id:
        return False
    try:
        celery_app.control.revoke(task_id, terminate=terminate)
        return True
    except Exception:
        logger.warning("Unable to revoke Celery task %s", task_id)
        return False


def _mark_task_cancelled(task: Task) -> None:
    if task.status == Task.Status.CANCELLED:
        return
    was_running = task.status == Task.Status.RUNNING
    task.status = Task.Status.CANCELLED
    update_fields = ["status", "updated_at"]
    if was_running:
        task.executed_at = timezone.now()
        update_fields.append("executed_at")
    task.save(update_fields=update_fields)
    from .task_step_service import cancel_task_steps

    cancel_task_steps(task)
    broadcast_task_status(task)


def _execution_stopped(cc: ChangeControl, task: Task) -> bool:
    cc.refresh_from_db()
    if cc.status == ChangeControl.Status.CANCELLED:
        _mark_task_cancelled(task)
        return True
    return cc.status != ChangeControl.Status.EXECUTING


@transaction.atomic
def create_change_control(
    title: str,
    description: str,
    task_ids: list[int],
    user,
    execution_mode: str = ChangeControl.ExecutionMode.SEQUENTIAL,
) -> ChangeControl:
    if execution_mode not in ChangeControl.ExecutionMode.values:
        raise ChangeControlError("Invalid execution mode. Choose sequential or parallel.")
    cc = ChangeControl.objects.create(
        title=title,
        description=description,
        status=ChangeControl.Status.DRAFT,
        execution_mode=execution_mode,
        created_by=user,
    )
    _log_event(cc, "created", f"Change Control created by {user.username}.", actor=user)
    if task_ids:
        add_tasks_to_change_control(cc, task_ids, user)
    return cc


@transaction.atomic
def add_tasks_to_change_control(cc: ChangeControl, task_ids: list[int], user) -> list[Task]:
    if cc.status != ChangeControl.Status.DRAFT:
        raise ChangeControlError("Cannot add tasks: the Change Control is no longer in draft.")

    tasks = list(Task.objects.select_related("device").filter(id__in=task_ids))
    if len(tasks) != len(set(task_ids)):
        raise ChangeControlError("One or more requested tasks were not found.")
    tasks_by_id = {task.id: task for task in tasks}
    next_position = (cc.tasks.aggregate(max_position=Max("change_control_position"))["max_position"] or 0) + 1

    attached: list[Task] = []
    for task_id in task_ids:
        task = tasks_by_id[task_id]
        if task.status != Task.Status.PENDING or task.change_control_id is not None:
            raise ChangeControlError(
                f"Task #{task.id} ({task.device.hostname}) is not available (status: {task.get_status_display()})."
            )
        task.change_control = cc
        task.status = Task.Status.IN_CHANGE_CONTROL
        task.change_control_position = next_position
        next_position += 1
        task.save(update_fields=["change_control", "status", "change_control_position", "updated_at"])
        attached.append(task)

    _log_event(
        cc,
        "tasks_added",
        f"{len(attached)} task(s) added: {', '.join(f'#{t.id} ({t.device.hostname})' for t in attached)}.",
        actor=user,
    )
    return attached


@transaction.atomic
def remove_task_from_change_control(cc: ChangeControl, task: Task, user) -> None:
    if cc.status != ChangeControl.Status.DRAFT:
        raise ChangeControlError("Cannot remove a task: the Change Control is no longer in draft.")
    if task.change_control_id != cc.id:
        raise ChangeControlError("This task does not belong to this Change Control.")

    task.change_control = None
    task.status = Task.Status.PENDING
    task.change_control_position = None
    task.save(update_fields=["change_control", "status", "change_control_position", "updated_at"])
    _log_event(cc, "task_removed", f"Task #{task.id} ({task.device.hostname}) removed.", actor=user)


@transaction.atomic
def reorder_change_control_tasks(cc: ChangeControl, task_ids: list[int], user) -> ChangeControl:
    if cc.status != ChangeControl.Status.DRAFT:
        raise ChangeControlError("Cannot reorder tasks: the Change Control is no longer in draft.")
    if not isinstance(task_ids, list) or any(
        not isinstance(task_id, int) or isinstance(task_id, bool) for task_id in task_ids
    ):
        raise ChangeControlError("task_ids must be a list of task IDs.")

    tasks = list(cc.tasks.all())
    expected_ids = {task.id for task in tasks}
    if len(task_ids) != len(tasks) or len(set(task_ids)) != len(task_ids) or set(task_ids) != expected_ids:
        raise ChangeControlError("task_ids must contain every Change Control task exactly once.")

    positions = {task_id: position for position, task_id in enumerate(task_ids, start=1)}
    for task in tasks:
        task.change_control_position = positions[task.id]
        task.save(update_fields=["change_control_position", "updated_at"])
    _log_event(cc, "tasks_reordered", f"Task order updated by {user.username}.", actor=user)
    return cc


@transaction.atomic
def submit_change_control(cc: ChangeControl, user) -> ChangeControl:
    if cc.status != ChangeControl.Status.DRAFT:
        raise ChangeControlError("Only a draft Change Control can be submitted for approval.")
    if not cc.tasks.exists():
        raise ChangeControlError("Add at least one task before submitting the Change Control.")

    cc.status = ChangeControl.Status.PENDING_APPROVAL
    cc.submitted_by = user
    cc.submitted_at = timezone.now()
    cc.save(update_fields=["status", "submitted_by", "submitted_at", "updated_at"])
    _log_event(
        cc, "submitted", f"Change Control submitted for diff review and approval by {user.username}.", actor=user
    )
    return cc


def _reset_tasks_for_review(cc: ChangeControl) -> None:
    cc.tasks.exclude(status__in=(Task.Status.COMPLETED, Task.Status.CANCELLED, Task.Status.SUPERSEDED)).update(
        status=Task.Status.IN_CHANGE_CONTROL,
        approved_running_config_hash="",
        error_message="",
        executed_at=None,
        updated_at=timezone.now(),
    )
    for task in cc.tasks.all():
        broadcast_task_status(task)


@transaction.atomic
def return_change_control_to_draft(cc: ChangeControl, user) -> ChangeControl:
    if cc.status != ChangeControl.Status.PENDING_APPROVAL:
        raise ChangeControlError("Only a submitted Change Control can be returned to draft.")
    cc.status = ChangeControl.Status.DRAFT
    cc.submitted_by = None
    cc.submitted_at = None
    cc.reviewed_by = None
    cc.reviewed_at = None
    cc.review_comment = ""
    cc.save(
        update_fields=[
            "status",
            "submitted_by",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
            "review_comment",
            "updated_at",
        ]
    )
    _reset_tasks_for_review(cc)
    _log_event(cc, "returned_to_draft", f"Change Control returned to draft by {user.username}.", actor=user)
    broadcast_cc_status(cc, message="Change Control returned to draft.")
    return cc


@transaction.atomic
def return_change_control_to_review(cc: ChangeControl, user) -> ChangeControl:
    if cc.status != ChangeControl.Status.APPROVED:
        raise ChangeControlError("Only an approved Change Control can be returned to review.")
    cc.status = ChangeControl.Status.PENDING_APPROVAL
    cc.reviewed_by = None
    cc.reviewed_at = None
    cc.review_comment = ""
    cc.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])
    _reset_tasks_for_review(cc)
    _log_event(cc, "returned_to_review", f"Change Control returned to review by {user.username}.", actor=user)
    broadcast_cc_status(cc, message="Change Control returned to review.")
    return cc


@transaction.atomic
def approve_change_control(cc: ChangeControl, user, comment: str = "") -> ChangeControl:
    if cc.status != ChangeControl.Status.PENDING_APPROVAL:
        raise ChangeControlError("Only a Change Control pending approval can be approved.")

    if not user.can_approve_cc:
        raise ChangeControlError("Insufficient rights: only an Approver or Administrator can approve.")

    cc.status = ChangeControl.Status.APPROVED
    cc.reviewed_by = user
    cc.reviewed_at = timezone.now()
    cc.review_comment = comment or "Diffs reviewed and approved."
    cc.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])

    tasks_to_approve = cc.tasks.filter(status=Task.Status.IN_CHANGE_CONTROL).select_related("device")
    for task in tasks_to_approve:
        task.approved_running_config_hash = _running_config_hash(task.device.running_config)
        task.save(update_fields=["approved_running_config_hash"])
    tasks_to_approve.update(status=Task.Status.APPROVED)
    _log_event(cc, "approved", f"Approved by {user.username}. Comment: {cc.review_comment}", actor=user)
    return cc


@transaction.atomic
def reject_change_control(cc: ChangeControl, user, comment: str = "") -> ChangeControl:
    if cc.status != ChangeControl.Status.PENDING_APPROVAL:
        raise ChangeControlError("Only a Change Control pending approval can be rejected.")
    if not user.can_approve_cc:
        raise ChangeControlError("Insufficient rights: only an Approver or Administrator can reject.")
    if not (comment or "").strip():
        raise ChangeControlError("A justification comment is required to reject a Change Control.")

    cc.status = ChangeControl.Status.REJECTED
    cc.reviewed_by = user
    cc.reviewed_at = timezone.now()
    cc.review_comment = comment.strip()
    cc.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])

    # Release tasks back to pending so operators can adjust diffs or regroup them.
    released_ids = list(cc.tasks.values_list("id", flat=True))
    cc.tasks.update(status=Task.Status.PENDING, change_control=None)
    _log_event(
        cc,
        "rejected",
        f"Rejected by {user.username} : {cc.review_comment} ({len(released_ids)} task(s) returned to pending).",
        actor=user,
    )
    return cc


@transaction.atomic
def cancel_change_control(cc: ChangeControl, user) -> ChangeControl:
    if cc.status == ChangeControl.Status.EXECUTING:
        tasks = list(cc.tasks.exclude(status__in=_TERMINAL_TASK_STATUSES))
        for task in tasks:
            _mark_task_cancelled(task)
        cc.status = ChangeControl.Status.CANCELLED
        cc.save(update_fields=["status", "updated_at"])
        _log_event(
            cc,
            "cancelled",
            f"Cancelled by {user.username} ({len(tasks)} task(s) cancelled).",
            actor=user,
        )
        _revoke_celery_task(cc.celery_task_id, terminate=True)
        broadcast_cc_status(cc, event_type="cc_finished", message="Execution cancelled.")
        return cc

    if cc.status not in (
        ChangeControl.Status.DRAFT,
        ChangeControl.Status.PENDING_APPROVAL,
        ChangeControl.Status.APPROVED,
    ):
        raise ChangeControlError("This Change Control can no longer be cancelled.")

    released_ids = list(cc.tasks.values_list("id", flat=True))
    cc.tasks.update(status=Task.Status.PENDING, change_control=None)
    cc.status = ChangeControl.Status.CANCELLED
    cc.save(update_fields=["status", "updated_at"])
    _log_event(cc, "cancelled", f"Cancelled by {user.username} ({len(released_ids)} task(s) released).", actor=user)
    return cc


@transaction.atomic
def fail_change_control_execution(cc: ChangeControl, message: str, revoke: bool = False) -> ChangeControl:
    cc.refresh_from_db()
    if cc.status != ChangeControl.Status.EXECUTING:
        return cc

    now = timezone.now()
    tasks = list(cc.tasks.exclude(status__in=_TERMINAL_TASK_STATUSES))
    for task in tasks:
        was_running = task.status == Task.Status.RUNNING
        task.status = Task.Status.FAILED
        task.error_message = message
        update_fields = ["status", "error_message", "updated_at"]
        if was_running:
            task.executed_at = now
            update_fields.append("executed_at")
        task.save(update_fields=update_fields)
        broadcast_task_status(task)

    cc.status = ChangeControl.Status.COMPLETED_WITH_ERRORS
    cc.save(update_fields=["status", "updated_at"])
    _log_event(cc, "execution_failed", message)
    if revoke:
        _revoke_celery_task(cc.celery_task_id, terminate=True)
    broadcast_cc_status(cc, event_type="cc_finished", message=message)
    return cc


def recover_stale_executions(now=None) -> dict:
    timeout = getattr(
        settings,
        "CELERY_STALE_EXECUTION_TIMEOUT",
        getattr(settings, "CELERY_TASK_TIME_LIMIT", 600),
    )
    if not timeout or timeout <= 0:
        return {"recovered": 0}

    cutoff = (now or timezone.now()) - timedelta(seconds=timeout)
    recovered = 0
    executing_ccs = ChangeControl.objects.filter(status=ChangeControl.Status.EXECUTING).prefetch_related("tasks")
    for cc in executing_ccs:
        tasks = list(cc.tasks.all())
        if any(task.steps.exists() and task.status not in _TERMINAL_TASK_STATUSES for task in tasks):
            continue
        last_activity = max([cc.updated_at] + [task.updated_at for task in tasks])
        if last_activity >= cutoff:
            continue
        message = f"Execution timed out after {timeout} seconds and was recovered."
        fail_change_control_execution(cc, message, revoke=True)
        recovered += 1
    return {"recovered": recovered}


def queue_change_control_execution(cc: ChangeControl, user) -> ChangeControl:
    """
    Validate an APPROVED Change Control, mark it EXECUTING, and enqueue its
    execution on Celery.
    """
    if cc.status != ChangeControl.Status.APPROVED:
        raise ChangeControlError("Execution refused: a Change Control must be approved before it can be executed.")
    if not user.can_approve_cc:
        raise ChangeControlError("Insufficient rights: only an Approver or Administrator can execute.")

    cc.status = ChangeControl.Status.EXECUTING
    cc.executed_by = user
    cc.executed_at = timezone.now()
    cc.save(update_fields=["status", "executed_by", "executed_at", "updated_at"])
    _log_event(cc, "execution_queued", f"Execution queued on Celery by {user.username}.", actor=user)
    broadcast_cc_status(cc, message=f"Execution queued on Celery by {user.username}.")

    from configmanager.tasks import execute_change_control_task

    try:
        async_result = execute_change_control_task.delay(cc.id, user.id)
    except (OperationalError, ConnectionError, AMQPError, RedisError, TimeoutError):
        cc.status = ChangeControl.Status.APPROVED
        cc.executed_by = None
        cc.executed_at = None
        cc.celery_task_id = ""
        cc.save(
            update_fields=[
                "status",
                "executed_by",
                "executed_at",
                "celery_task_id",
                "updated_at",
            ]
        )
        _log_event(cc, "execution_queue_failed", "Unable to queue execution: Celery is unavailable.", actor=user)
        broadcast_cc_status(cc, message="Unable to queue execution: Celery is unavailable.")
        raise ChangeControlUnavailableError("Execution could not be queued because Celery is unavailable.")

    cc.refresh_from_db()
    cc.celery_task_id = async_result.id or ""
    cc.save(update_fields=["celery_task_id", "updated_at"])
    broadcast_cc_status(cc, message=f"Job Celery #{cc.celery_task_id} started.")
    return ChangeControl.objects.get(pk=cc.pk)


def retry_change_control_execution(cc: ChangeControl, user) -> ChangeControl:
    if cc.status != ChangeControl.Status.COMPLETED_WITH_ERRORS:
        raise ChangeControlError("Only a Change Control completed with errors can be retried.")
    if not user.can_approve_cc:
        raise ChangeControlError("Insufficient rights: only an Approver or Administrator can retry execution.")

    with transaction.atomic():
        from .task_step_service import reset_task_steps_for_retry

        retry_tasks = list(
            cc.tasks.filter(
                status__in=(
                    Task.Status.FAILED,
                    Task.Status.RUNNING,
                    Task.Status.WAITING,
                    Task.Status.PENDING,
                    Task.Status.IN_CHANGE_CONTROL,
                    Task.Status.APPROVED,
                )
            )
        )
        for task in retry_tasks:
            reset_task_steps_for_retry(task)
        cc.tasks.filter(pk__in=[task.pk for task in retry_tasks]).update(
            status=Task.Status.APPROVED,
            error_message="",
            executed_at=None,
            updated_at=timezone.now(),
        )
        cc.status = ChangeControl.Status.APPROVED
        cc.celery_task_id = ""
        cc.save(update_fields=["status", "celery_task_id", "updated_at"])
        _log_event(
            cc,
            "execution_retry_queued",
            f"Execution retry requested by {user.username}.",
            actor=user,
        )

    return queue_change_control_execution(cc, user)


class _ExecutionStopped(Exception):
    pass


def _fail_task_unexpectedly(cc: ChangeControl, task: Task, user, exc: Exception) -> bool:
    cc.refresh_from_db()
    if cc.status != ChangeControl.Status.EXECUTING:
        if cc.status == ChangeControl.Status.CANCELLED:
            _mark_task_cancelled(task)
        return False
    task.refresh_from_db()
    if task.status in _TERMINAL_TASK_STATUSES:
        return task.status == Task.Status.FAILED
    task.status = Task.Status.FAILED
    task.error_message = "Execution failed unexpectedly. Check the worker logs."
    task.executed_at = timezone.now()
    task.save(update_fields=["status", "error_message", "executed_at", "updated_at"])
    broadcast_task_status(task)
    _log_event(
        cc,
        "task_failed",
        f"Task #{task.id} ({task.device.hostname}) failed unexpectedly ({type(exc).__name__}).",
        actor=user,
    )
    return True


def _resubmit_change_control_for_validation(cc: ChangeControl, user, device: Device) -> ChangeControl:
    cc.refresh_from_db()
    if cc.status not in (ChangeControl.Status.APPROVED, ChangeControl.Status.EXECUTING):
        return cc
    cc.status = ChangeControl.Status.PENDING_APPROVAL
    cc.submitted_by = user
    cc.submitted_at = timezone.now()
    cc.reviewed_by = None
    cc.reviewed_at = None
    cc.review_comment = ""
    cc.save(
        update_fields=[
            "status",
            "submitted_by",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
            "review_comment",
            "updated_at",
        ]
    )
    _reset_tasks_for_review(cc)
    _log_event(
        cc,
        "resubmitted_for_validation",
        f"Running config changed on {device.hostname} after approval; validation is required again.",
        actor=user,
    )
    broadcast_cc_status(cc, message="Running config changed after approval; validation is required again.")
    return cc


def resubmit_approved_change_controls_for_device(device: Device) -> None:
    approved_ccs = ChangeControl.objects.filter(
        status=ChangeControl.Status.APPROVED,
        tasks__device=device,
    ).distinct()
    for cc in approved_ccs:
        tasks = cc.tasks.filter(device=device).exclude(status__in=_TERMINAL_TASK_STATUSES)
        for task in tasks:
            if task.approved_running_config_hash != _running_config_hash(device.running_config):
                user = cc.reviewed_by or cc.executed_by or cc.created_by
                _resubmit_change_control_for_validation(cc, user, device)
                break


def _preflight_execution(cc: ChangeControl, tasks: list[Task], user) -> dict | None:
    if cc.reviewed_at is None:
        return {}
    preflight = {}
    for task in tasks:
        task.refresh_from_db()
        if task.status in _TERMINAL_TASK_STATUSES:
            continue
        driver = get_driver(task.device)
        pre_res = driver.get_running_config()
        preflight[task.id] = (driver, pre_res)
        if not pre_res.success:
            continue
        if task.approved_running_config_hash != _running_config_hash(pre_res.running_config):
            _resubmit_change_control_for_validation(cc, user, task.device)
            return None
    return preflight


def _execute_task(cc: ChangeControl, task: Task, user, preflight: dict | None = None) -> bool:
    if _execution_stopped(cc, task):
        raise _ExecutionStopped
    task.refresh_from_db()
    if task.status == Task.Status.CANCELLED:
        return False
    if task.status in (Task.Status.COMPLETED, Task.Status.FAILED, Task.Status.SUPERSEDED):
        return task.status == Task.Status.FAILED

    device: Device = task.device
    updated = Task.objects.filter(
        pk=task.pk,
        status__in=(Task.Status.PENDING, Task.Status.IN_CHANGE_CONTROL, Task.Status.APPROVED, Task.Status.RUNNING),
    ).update(
        status=Task.Status.RUNNING,
        execution_log="",
        error_message="",
        updated_at=timezone.now(),
    )
    if not updated:
        task.refresh_from_db()
        if task.status in _TERMINAL_TASK_STATUSES:
            return task.status == Task.Status.FAILED
        raise _ExecutionStopped
    task.refresh_from_db()
    broadcast_task_status(task)

    if preflight is not None and task.id in preflight:
        driver, pre_res = preflight[task.id]
    else:
        driver = get_driver(device)
        pre_res = driver.get_running_config()
    if _execution_stopped(cc, task):
        raise _ExecutionStopped
    if not pre_res.success:
        task.status = Task.Status.FAILED
        task.error_message = pre_res.error or pre_res.message
        task.execution_log = pre_res.log
        task.executed_at = timezone.now()
        task.save(update_fields=["status", "error_message", "execution_log", "executed_at", "updated_at"])
        broadcast_task_log(task, pre_res.log)
        broadcast_task_status(task)
        device.status = Device.SyncStatus.UNREACHABLE
        device.save(update_fields=["status", "updated_at"])
        _log_event(
            cc,
            "task_failed",
            f"Task #{task.id} ({device.hostname}) failed (pre-check): {task.error_message}",
            actor=user,
        )
        return True

    task.previous_config = pre_res.running_config
    diff_text, diff_stats = compute_diff(task.previous_config, task.proposed_config)
    task.diff_unified = diff_text
    task.diff_stats = diff_stats
    task.execution_log = pre_res.log or ""
    broadcast_task_log(task, pre_res.log or "")

    if task.proposed_config and pre_res.running_config == task.proposed_config:
        task.status = Task.Status.COMPLETED
        task.error_message = ""
        task.executed_at = timezone.now()
        task.save(
            update_fields=[
                "previous_config",
                "diff_unified",
                "diff_stats",
                "execution_log",
                "error_message",
                "status",
                "executed_at",
                "updated_at",
            ]
        )
        broadcast_task_status(task)
        device.running_config = pre_res.running_config
        device.last_sync_at = timezone.now()
        device.save(update_fields=["running_config", "last_sync_at", "updated_at"])
        update_device_sync_status(device)
        _log_event(
            cc,
            "task_completed",
            f"Task #{task.id} ({device.hostname}) already matches the proposed configuration.",
            actor=user,
        )
        return False

    if _execution_stopped(cc, task):
        raise _ExecutionStopped
    apply_res = driver.apply_config(task.proposed_config)
    task.execution_log = f"{pre_res.log}\n{apply_res.log}".strip()
    task.executed_at = timezone.now()

    if apply_res.success:
        task.status = Task.Status.COMPLETED
        task.error_message = ""
        task.save(
            update_fields=[
                "previous_config",
                "diff_unified",
                "diff_stats",
                "execution_log",
                "error_message",
                "status",
                "executed_at",
                "updated_at",
            ]
        )
        broadcast_task_log(task, apply_res.log or "")
        broadcast_task_status(task)
        device.running_config = apply_res.running_config
        device.last_sync_at = timezone.now()
        device.save(update_fields=["running_config", "last_sync_at", "updated_at"])
        update_device_sync_status(device)
        _log_event(
            cc,
            "task_completed",
            f"Task #{task.id} ({device.hostname}) applied successfully.",
            actor=user,
        )
        return False

    task.status = Task.Status.FAILED
    task.error_message = apply_res.error or apply_res.message
    task.save(
        update_fields=[
            "previous_config",
            "diff_unified",
            "diff_stats",
            "execution_log",
            "error_message",
            "status",
            "executed_at",
            "updated_at",
        ]
    )
    broadcast_task_log(task, apply_res.log or "")
    broadcast_task_status(task)
    _log_event(
        cc,
        "task_failed",
        f"Task #{task.id} ({device.hostname}) failed: {task.error_message}",
        actor=user,
    )
    return True


def _execute_task_safely(cc: ChangeControl, task: Task, user, preflight: dict | None = None) -> bool:
    try:
        return _execute_task(cc, task, user, preflight)
    except _ExecutionStopped:
        raise
    except (SoftTimeLimitExceeded, TimeLimitExceeded):
        raise
    except Exception as exc:
        logger.warning("Unexpected task #%s execution error (%s)", task.id, type(exc).__name__)
        return _fail_task_unexpectedly(cc, task, user, exc)


def _execute_device_tasks(cc_id: int, tasks: list[Task], user, preflight: dict | None = None) -> bool:
    cc = ChangeControl.objects.get(pk=cc_id)
    any_failed = False
    for task in tasks:
        any_failed = _execute_task_safely(cc, task, user, preflight) or any_failed
    return any_failed


def _execute_tasks_parallel(cc: ChangeControl, tasks: list[Task], user, preflight: dict | None = None) -> bool | None:
    tasks_by_device: dict[int, list[Task]] = {}
    for task in tasks:
        tasks_by_device.setdefault(task.device_id, []).append(task)

    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        any_failed = False
        try:
            for device_tasks in tasks_by_device.values():
                any_failed = _execute_device_tasks(cc.pk, device_tasks, user, preflight) or any_failed
        except _ExecutionStopped:
            return None
        return any_failed

    max_workers = min(len(tasks_by_device), getattr(settings, "CELERY_PARALLEL_WORKERS", 4))
    any_failed = False
    stopped = False
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(_execute_device_tasks, cc.pk, device_tasks, user, preflight)
            for device_tasks in tasks_by_device.values()
        ]
        for future in as_completed(futures):
            try:
                any_failed = future.result() or any_failed
            except _ExecutionStopped:
                stopped = True
                for pending in futures:
                    pending.cancel()
            except Exception:
                for pending in futures:
                    pending.cancel()
                raise
    if stopped:
        return None
    return any_failed


def _finalize_stepped_change_control(cc: ChangeControl, user) -> ChangeControl:
    cc.refresh_from_db()
    if cc.status != ChangeControl.Status.EXECUTING:
        return cc
    tasks = list(cc.tasks.all())
    if any(task.status not in _TERMINAL_TASK_STATUSES for task in tasks):
        return cc
    any_failed = any(task.status in (Task.Status.FAILED, Task.Status.CANCELLED) for task in tasks)
    final_status = ChangeControl.Status.COMPLETED_WITH_ERRORS if any_failed else ChangeControl.Status.COMPLETED
    updated = ChangeControl.objects.filter(pk=cc.pk, status=ChangeControl.Status.EXECUTING).update(
        status=final_status,
        updated_at=timezone.now(),
    )
    if not updated:
        cc.refresh_from_db()
        return cc
    cc.status = final_status
    _log_event(
        cc,
        "execution_finished",
        f"Execution finished: {cc.get_status_display()}.",
        actor=user,
    )
    broadcast_cc_status(cc, event_type="cc_finished", message=f"Execution finished: {cc.get_status_display()}.")
    return cc


def _execute_continuation_task(cc: ChangeControl, task: Task, user) -> tuple[bool, bool]:
    task.refresh_from_db()
    if task.status in _TERMINAL_TASK_STATUSES:
        return task.status in (Task.Status.FAILED, Task.Status.CANCELLED), False
    if task.steps.exists():
        if task.status in (Task.Status.RUNNING, Task.Status.WAITING):
            return False, True
        from .task_step_service import start_task_steps

        start_task_steps(task)
        return False, True
    preflight = _preflight_execution(cc, [task], user)
    if preflight is None:
        return False, True
    try:
        failed = _execute_task(cc, task, user, preflight)
    except _ExecutionStopped:
        return False, True
    return failed, False


def _continue_sequential_stepped(cc: ChangeControl, user) -> ChangeControl:
    for task in cc.ordered_tasks:
        _, awaiting = _execute_continuation_task(cc, task, user)
        if awaiting or cc.status != ChangeControl.Status.EXECUTING:
            return cc
    return _finalize_stepped_change_control(cc, user)


def _continue_device_group(cc: ChangeControl, device_id: int, user) -> None:
    tasks = (
        cc.tasks.filter(device_id=device_id)
        .select_related("device", "revision")
        .order_by("change_control_position", "id")
    )
    for task in tasks:
        _, awaiting = _execute_continuation_task(cc, task, user)
        if awaiting or cc.status != ChangeControl.Status.EXECUTING:
            return


def _continue_parallel_stepped(cc: ChangeControl, user) -> ChangeControl:
    device_ids = list(cc.tasks.order_by().values_list("device_id", flat=True).distinct())
    try:
        if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False) or len(device_ids) == 1:
            for device_id in device_ids:
                _continue_device_group(cc, device_id, user)
        else:
            max_workers = min(len(device_ids), getattr(settings, "CELERY_PARALLEL_WORKERS", 4))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [executor.submit(_continue_device_group, cc, device_id, user) for device_id in device_ids]
                for future in as_completed(futures):
                    future.result()
    except _ExecutionStopped:
        return cc
    return _finalize_stepped_change_control(cc, user)


def continue_change_control_execution(change_control_id: int) -> ChangeControl:
    cc = ChangeControl.objects.select_related("executed_by", "reviewed_by", "created_by").get(pk=change_control_id)
    if cc.status != ChangeControl.Status.EXECUTING:
        return cc
    user = cc.executed_by or cc.reviewed_by or cc.created_by
    task_count = cc.tasks.count()
    if cc.execution_mode == ChangeControl.ExecutionMode.PARALLEL and task_count > 1:
        return _continue_parallel_stepped(cc, user)
    return _continue_sequential_stepped(cc, user)


def reconcile_change_control_steps() -> dict:
    scheduled = 0
    change_controls = ChangeControl.objects.filter(status=ChangeControl.Status.EXECUTING).prefetch_related(
        "tasks__steps", "tasks__device", "tasks__revision"
    )
    for cc in change_controls:
        stepped_tasks = [task for task in cc.tasks.all() if task.steps.all()]
        if not stepped_tasks or not all(task.status in _TERMINAL_TASK_STATUSES for task in stepped_tasks):
            continue
        from configmanager.tasks import continue_change_control_task

        try:
            continue_change_control_task.delay(cc.id)
            scheduled += 1
        except (OperationalError, ConnectionError, AMQPError, RedisError, TimeoutError) as exc:
            logger.warning("Unable to reconcile Change Control #%s: %s", cc.id, exc)
    return {"scheduled": scheduled}


def execute_change_control(cc: ChangeControl, user, already_started: bool = False) -> ChangeControl:
    """
    Execute an APPROVED Change Control (or one already transitioned to EXECUTING
    by queue_change_control_execution) by pushing each task's proposed configuration
    to its target device via the configured driver (simulated or real SSH/eAPI).
    """
    if not already_started:
        if cc.status != ChangeControl.Status.APPROVED:
            raise ChangeControlError("Execution refused: a Change Control must be approved before it can be executed.")
        if user is None or not user.can_approve_cc:
            raise ChangeControlError("Insufficient rights: only an Approver or Administrator can execute.")

        cc.status = ChangeControl.Status.EXECUTING
        cc.executed_by = user
        cc.executed_at = timezone.now()
        cc.save(update_fields=["status", "executed_by", "executed_at", "updated_at"])
    elif cc.status == ChangeControl.Status.CANCELLED:
        return cc
    elif cc.status != ChangeControl.Status.EXECUTING:
        raise ChangeControlError("Execution refused: the Change Control is not in 'Executing' state.")

    username = user.username if user is not None else "celery"
    _log_event(cc, "execution_started", f"Execution started by {username} (Celery worker).", actor=user)
    broadcast_cc_status(cc, message=f"Execution started by {username}.")

    tasks = list(cc.ordered_tasks)
    preflight = _preflight_execution(cc, tasks, user)
    if preflight is None:
        return cc
    if any(task.steps.exists() for task in tasks):
        if cc.execution_mode == ChangeControl.ExecutionMode.PARALLEL and len(tasks) > 1:
            return _continue_parallel_stepped(cc, user)
        return _continue_sequential_stepped(cc, user)
    if cc.execution_mode == ChangeControl.ExecutionMode.PARALLEL and len(tasks) > 1:
        parallel_result = _execute_tasks_parallel(cc, tasks, user, preflight)
        if parallel_result is None:
            cc.refresh_from_db()
            return cc
        any_failed = parallel_result
    else:
        any_failed = False
        for task in tasks:
            try:
                any_failed = _execute_task(cc, task, user, preflight) or any_failed
            except _ExecutionStopped:
                return cc

    cc.refresh_from_db()
    if cc.status != ChangeControl.Status.EXECUTING:
        return cc
    final_status = ChangeControl.Status.COMPLETED_WITH_ERRORS if any_failed else ChangeControl.Status.COMPLETED
    updated = ChangeControl.objects.filter(pk=cc.pk, status=ChangeControl.Status.EXECUTING).update(
        status=final_status,
        updated_at=timezone.now(),
    )
    if not updated:
        cc.refresh_from_db()
        return cc
    cc.status = final_status
    _log_event(
        cc,
        "execution_finished",
        f"Execution finished: {cc.get_status_display()}.",
        actor=user,
    )
    broadcast_cc_status(cc, event_type="cc_finished", message=f"Execution finished: {cc.get_status_display()}.")
    return cc
