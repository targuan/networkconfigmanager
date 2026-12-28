from django.conf import settings
from django.db import transaction
from django.utils import timezone

from configmanager.drivers.factory import get_driver
from configmanager.models import (
    ChangeControl,
    ChangeControlEvent,
    Device,
    Task,
    User,
)

from .diff_engine import compute_diff
from .realtime import broadcast_cc_status, broadcast_task_log, broadcast_task_status
from .task_service import update_device_sync_status


class ChangeControlError(Exception):
    """Domain error raised for invalid Change Control transitions or policies."""


def _log_event(cc: ChangeControl, event_type: str, message: str, actor=None) -> None:
    ChangeControlEvent.objects.create(
        change_control=cc,
        event_type=event_type,
        message=message,
        actor=actor,
    )


@transaction.atomic
def create_change_control(title: str, description: str, task_ids: list[int], user) -> ChangeControl:
    cc = ChangeControl.objects.create(
        title=title,
        description=description,
        status=ChangeControl.Status.DRAFT,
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

    attached: list[Task] = []
    for task in tasks:
        if task.status != Task.Status.PENDING or task.change_control_id is not None:
            raise ChangeControlError(
                f"Task #{task.id} ({task.device.hostname}) is not available (status: {task.get_status_display()})."
            )
        task.change_control = cc
        task.status = Task.Status.IN_CHANGE_CONTROL
        task.save(update_fields=["change_control", "status", "updated_at"])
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
    task.save(update_fields=["change_control", "status", "updated_at"])
    _log_event(cc, "task_removed", f"Task #{task.id} ({task.device.hostname}) removed.", actor=user)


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


@transaction.atomic
def approve_change_control(cc: ChangeControl, user, comment: str = "") -> ChangeControl:
    if cc.status != ChangeControl.Status.PENDING_APPROVAL:
        raise ChangeControlError("Only a Change Control pending approval can be approved.")

    if user.role not in (User.Role.APPROVER, User.Role.ADMIN) and not user.is_superuser:
        raise ChangeControlError("Insufficient rights: only an Approver or Administrator can approve.")

    is_own_cc = cc.created_by_id == user.id or cc.submitted_by_id == user.id
    if is_own_cc and not ((user.role == User.Role.ADMIN or user.is_superuser) and settings.ALLOW_ADMIN_SELF_APPROVAL):
        raise ChangeControlError(
            "Separation of duties: you cannot approve a Change Control that you created or submitted yourself."
        )

    cc.status = ChangeControl.Status.APPROVED
    cc.reviewed_by = user
    cc.reviewed_at = timezone.now()
    cc.review_comment = comment or "Diffs reviewed and approved."
    cc.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_comment", "updated_at"])

    cc.tasks.update(status=Task.Status.APPROVED)
    _log_event(cc, "approved", f"Approved by {user.username}. Comment: {cc.review_comment}", actor=user)
    return cc


@transaction.atomic
def reject_change_control(cc: ChangeControl, user, comment: str = "") -> ChangeControl:
    if cc.status != ChangeControl.Status.PENDING_APPROVAL:
        raise ChangeControlError("Only a Change Control pending approval can be rejected.")
    if user.role not in (User.Role.APPROVER, User.Role.ADMIN) and not user.is_superuser:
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


def queue_change_control_execution(cc: ChangeControl, user) -> ChangeControl:
    """
    Validate an APPROVED Change Control, mark it EXECUTING, and enqueue its
    execution on Celery.
    """
    if cc.status != ChangeControl.Status.APPROVED:
        raise ChangeControlError("Execution refused: a Change Control must be approved before it can be executed.")
    if user.role not in (User.Role.APPROVER, User.Role.ADMIN) and not user.is_superuser:
        raise ChangeControlError("Insufficient rights: only an Approver or Administrator can execute.")

    cc.status = ChangeControl.Status.EXECUTING
    cc.executed_by = user
    cc.executed_at = timezone.now()
    cc.save(update_fields=["status", "executed_by", "executed_at", "updated_at"])
    _log_event(cc, "execution_queued", f"Execution queued on Celery by {user.username}.", actor=user)
    broadcast_cc_status(cc, message=f"Execution queued on Celery by {user.username}.")

    from configmanager.tasks import execute_change_control_task

    async_result = execute_change_control_task.delay(cc.id, user.id)
    cc.celery_task_id = async_result.id or ""
    cc.save(update_fields=["celery_task_id", "updated_at"])
    broadcast_cc_status(cc, message=f"Job Celery #{cc.celery_task_id} started.")
    return cc


def execute_change_control(cc: ChangeControl, user, already_started: bool = False) -> ChangeControl:
    """
    Execute an APPROVED Change Control (or one already transitioned to EXECUTING
    by queue_change_control_execution) by pushing each task's proposed configuration
    to its target device via the configured driver (simulated or real SSH/eAPI).
    """
    if not already_started:
        if cc.status != ChangeControl.Status.APPROVED:
            raise ChangeControlError("Execution refused: a Change Control must be approved before it can be executed.")
        if user is None or (user.role not in (User.Role.APPROVER, User.Role.ADMIN) and not user.is_superuser):
            raise ChangeControlError("Insufficient rights: only an Approver or Administrator can execute.")

        cc.status = ChangeControl.Status.EXECUTING
        cc.executed_by = user
        cc.executed_at = timezone.now()
        cc.save(update_fields=["status", "executed_by", "executed_at", "updated_at"])
    elif cc.status != ChangeControl.Status.EXECUTING:
        raise ChangeControlError("Execution refused: the Change Control is not in 'Executing' state.")

    username = user.username if user is not None else "celery"
    _log_event(cc, "execution_started", f"Execution started by {username} (Celery worker).", actor=user)
    broadcast_cc_status(cc, message=f"Execution started by {username}.")

    tasks = list(cc.tasks.select_related("device", "configlet").order_by("id"))
    any_failed = False

    for task in tasks:
        device: Device = task.device
        task.status = Task.Status.RUNNING
        task.execution_log = ""
        task.error_message = ""
        task.save(update_fields=["status", "execution_log", "error_message", "updated_at"])
        broadcast_task_status(task)

        driver = get_driver(device)

        # Capture fresh pre-change running config snapshot
        pre_res = driver.get_running_config()
        if not pre_res.success:
            any_failed = True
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
            continue

        task.previous_config = pre_res.running_config
        diff_text, diff_stats = compute_diff(task.previous_config, task.proposed_config)
        task.diff_unified = diff_text
        task.diff_stats = diff_stats
        task.execution_log = pre_res.log or ""
        broadcast_task_log(task, pre_res.log or "")

        # Push configuration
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
        else:
            any_failed = True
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

    cc.status = ChangeControl.Status.COMPLETED_WITH_ERRORS if any_failed else ChangeControl.Status.COMPLETED
    cc.save(update_fields=["status", "updated_at"])
    _log_event(
        cc,
        "execution_finished",
        f"Execution finished: {cc.get_status_display()}.",
        actor=user,
    )
    broadcast_cc_status(cc, event_type="cc_finished", message=f"Execution finished: {cc.get_status_display()}.")
    return cc
