import logging

from celery import shared_task
from django.utils import timezone

from .drivers.factory import get_driver
from .metrics import DRIFTS_DETECTED, TASKS_COMPLETED, TASKS_FAILED, TASKS_STARTED
from .models import ChangeControl, Device, RunningConfigSnapshot, Task, User
from .services.change_control_service import execute_change_control
from .services.task_service import refresh_task_diff, update_device_sync_status

logger = logging.getLogger(__name__)


@shared_task(bind=True, name="configmanager.execute_change_control")
def execute_change_control_task(self, change_control_id: int, user_id: int | None = None) -> dict:
    """Execute an approved/queued Change Control asynchronously in a Celery worker."""
    cc = ChangeControl.objects.get(pk=change_control_id)
    user = User.objects.filter(pk=user_id).first() if user_id is not None else cc.executed_by

    logger.info("Starting Celery execution for ChangeControl #%s (task_id=%s)", cc.id, self.request.id)
    TASKS_STARTED.labels(task_type="change_control").inc()
    cc = execute_change_control(cc, user, already_started=True)
    if cc.status == ChangeControl.Status.COMPLETED:
        TASKS_COMPLETED.labels(task_type="change_control").inc()
    else:
        TASKS_FAILED.labels(task_type="change_control").inc()
    return {
        "change_control_id": cc.id,
        "status": cc.status,
        "celery_task_id": self.request.id or "",
    }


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
