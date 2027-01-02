import logging

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded, TimeLimitExceeded
from django.utils import timezone

from .drivers.factory import get_driver
from .metrics import DRIFTS_DETECTED, TASKS_COMPLETED, TASKS_FAILED, TASKS_STARTED
from .models import (
    ChangeControl,
    Device,
    ConfigurationRevision,
    ConfigurationRevisionDiff,
    RunningConfigSnapshot,
    Task,
    User,
)
from .services.change_control_service import (
    continue_change_control_execution,
    execute_change_control,
    fail_change_control_execution,
    recover_stale_executions,
    reconcile_change_control_steps,
)
from .services.diff_engine import compute_diff
from .services.os_upgrade_service import register_os_upgrade_handlers
from .services.task_step_service import execute_task_step, reconcile_due_steps
from .services.task_service import refresh_task_diff, update_device_sync_status

logger = logging.getLogger(__name__)


@shared_task(bind=True, name="configmanager.execute_change_control")
def execute_change_control_task(self, change_control_id: int, user_id: int | None = None) -> dict:
    """Execute an approved/queued Change Control asynchronously in a Celery worker."""
    cc = ChangeControl.objects.get(pk=change_control_id)
    user = User.objects.filter(pk=user_id).first() if user_id is not None else cc.executed_by

    if cc.status != ChangeControl.Status.EXECUTING:
        return {
            "change_control_id": cc.id,
            "status": cc.status,
            "celery_task_id": self.request.id or "",
        }

    logger.info("Starting Celery execution for ChangeControl #%s (task_id=%s)", cc.id, self.request.id)
    TASKS_STARTED.labels(task_type="change_control").inc()
    try:
        cc = execute_change_control(cc, user, already_started=True)
    except (SoftTimeLimitExceeded, TimeLimitExceeded):
        cc.refresh_from_db()
        if cc.status == ChangeControl.Status.EXECUTING:
            cc = fail_change_control_execution(cc, "Execution exceeded its Celery time limit.")
    except Exception as exc:
        cc.refresh_from_db()
        if cc.status == ChangeControl.Status.EXECUTING:
            logger.warning(
                "Unexpected Change Control #%s execution error (%s)",
                cc.id,
                type(exc).__name__,
            )
            cc = fail_change_control_execution(cc, "Execution failed unexpectedly. Check the worker logs.")
    if cc.status == ChangeControl.Status.COMPLETED:
        TASKS_COMPLETED.labels(task_type="change_control").inc()
    elif cc.status == ChangeControl.Status.COMPLETED_WITH_ERRORS:
        TASKS_FAILED.labels(task_type="change_control").inc()
    return {
        "change_control_id": cc.id,
        "status": cc.status,
        "celery_task_id": self.request.id or "",
    }


@shared_task(bind=True, name="configmanager.execute_task_step")
def execute_task_step_task(self, step_id: int) -> dict:
    register_os_upgrade_handlers()
    return execute_task_step(step_id)


@shared_task(name="configmanager.continue_change_control")
def continue_change_control_task(change_control_id: int) -> dict:
    cc = continue_change_control_execution(change_control_id)
    return {"change_control_id": cc.id, "status": cc.status}


@shared_task(name="configmanager.reconcile_task_steps")
def reconcile_task_steps_task() -> dict:
    result = reconcile_due_steps()
    result["change_controls"] = reconcile_change_control_steps()
    return result


@shared_task(name="configmanager.reconcile_stale_executions")
def reconcile_stale_executions_task() -> dict:
    return recover_stale_executions()


@shared_task(bind=True, name="configmanager.sync_device_running_config")
def sync_device_running_config_task(self, device_id: int) -> dict:
    """Fetch the running-config of a device asynchronously and refresh compliance status."""
    device = Device.objects.get(pk=device_id)
    driver = get_driver(device)
    TASKS_STARTED.labels(task_type="sync_running_config").inc()
    res = driver.get_running_config()
    if not res.success:
        TASKS_FAILED.labels(task_type="sync_running_config").inc()
        device.status = Device.SyncStatus.UNREACHABLE
        device.save(update_fields=["status", "updated_at"])
        return {
            "device_id": device.id,
            "success": False,
            "message": res.message,
            "error": res.error,
            "log": res.log,
        }

    TASKS_COMPLETED.labels(task_type="sync_running_config").inc()

    device.running_config = res.running_config
    device.last_sync_at = timezone.now()
    device.save(update_fields=["running_config", "last_sync_at", "updated_at"])
    RunningConfigSnapshot.objects.create(
        device=device, content=res.running_config, source=RunningConfigSnapshot.Source.SYNC
    )
    update_device_sync_status(device)
    device.refresh_from_db()
    return {
        "device_id": device.id,
        "success": True,
        "message": res.message,
        "log": res.log,
        "status": device.status,
    }


@shared_task(bind=True, name="configmanager.generate_revision_diff")
def generate_revision_diff_task(self, device_id: int, revision_id: int | None = None) -> dict:
    """Fetch a Napalm EOS running config and persist its full diff for a revision."""
    device = Device.objects.select_related("intended_revision").get(pk=device_id)
    revision = device.intended_revision
    if revision_id is not None:
        revision = ConfigurationRevision.objects.filter(pk=revision_id, device=device).first()
        if revision is None:
            return {"device_id": device.id, "revision_id": revision_id, "success": False, "error": "Revision not found"}

    TASKS_STARTED.labels(task_type="revision_diff").inc()
    driver = get_driver(device)
    res = driver.get_running_config()
    if not res.success:
        TASKS_FAILED.labels(task_type="revision_diff").inc()
        device.status = Device.SyncStatus.UNREACHABLE
        device.save(update_fields=["status", "updated_at"])
        return {
            "device_id": device.id,
            "revision_id": revision.id if revision is not None else None,
            "success": False,
            "message": res.message,
            "error": res.error,
            "log": res.log,
        }

    device.running_config = res.running_config
    device.last_sync_at = timezone.now()
    device.save(update_fields=["running_config", "last_sync_at", "updated_at"])
    snapshot = RunningConfigSnapshot.objects.create(
        device=device, content=res.running_config, source=RunningConfigSnapshot.Source.SYNC
    )
    update_device_sync_status(device)

    payload = {
        "device_id": device.id,
        "revision_id": revision.id if revision is not None else None,
        "success": True,
        "message": res.message,
        "log": res.log,
        "snapshot_id": snapshot.id,
        "diff_generated": revision is not None,
    }
    if revision is not None:
        diff_text, diff_stats = compute_diff(
            res.running_config,
            revision.content,
            from_label=f"{device.hostname}:running-config",
            to_label=f"{device.hostname}:v{revision.version}",
        )
        ConfigurationRevisionDiff.objects.update_or_create(
            revision=revision,
            defaults={
                "snapshot": snapshot,
                "base_config": res.running_config,
                "diff_unified": diff_text,
                "diff_stats": diff_stats,
            },
        )
        payload["diff_stats"] = diff_stats

    TASKS_COMPLETED.labels(task_type="revision_diff").inc()
    return payload


@shared_task(bind=True, name="configmanager.refresh_task_diff")
def refresh_task_diff_task(self, task_id: int) -> dict:
    """Fetch running-config and recompute unified diff for a pending/draft task."""
    task = Task.objects.select_related("device").get(pk=task_id)
    TASKS_STARTED.labels(task_type="refresh_diff").inc()
    task, ok, message = refresh_task_diff(task)
    if ok:
        TASKS_COMPLETED.labels(task_type="refresh_diff").inc()
    else:
        TASKS_FAILED.labels(task_type="refresh_diff").inc()
    return {
        "task_id": task.id,
        "success": ok,
        "message": message,
        "diff_stats": task.diff_stats,
    }


@shared_task(name="configmanager.detect_drift")
def detect_drift_task() -> dict:
    """Periodically sync real devices and alert on newly detected drifts."""
    real_devices = Device.objects.filter(connection_mode=Device.ConnectionMode.REAL).select_related("intended_revision")
    checked = 0
    new_drifts = 0
    for device in real_devices:
        driver = get_driver(device)
        res = driver.get_running_config()
        if not res.success:
            continue
        checked += 1
        previous_status = device.status
        device.running_config = res.running_config
        device.last_sync_at = timezone.now()
        device.save(update_fields=["running_config", "last_sync_at", "updated_at"])
        RunningConfigSnapshot.objects.create(
            device=device,
            content=res.running_config,
            source=RunningConfigSnapshot.Source.DRIFT_DETECTION,
        )
        update_device_sync_status(device)
        device.refresh_from_db()
        if previous_status == Device.SyncStatus.IN_SYNC and device.status == Device.SyncStatus.OUT_OF_SYNC:
            new_drifts += 1
            DRIFTS_DETECTED.inc()
            logger.warning(
                "New drift detected on device %s (hostname=%s)",
                device.id,
                device.hostname,
            )
    return {"checked": checked, "new_drifts": new_drifts}
