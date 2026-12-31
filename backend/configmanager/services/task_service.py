from django.db import transaction

from configmanager.drivers.factory import get_driver
from configmanager.models import Device, ConfigurationRevision, PlatformChoices, Task

from .diff_engine import compute_diff
from .realtime import broadcast_task_status


def queue_revision_diff(device: Device, revision: ConfigurationRevision | None = None):
    """Queue a Napalm EOS full-config diff when the device is eligible."""
    if not (
        device.connection_mode == Device.ConnectionMode.REAL
        and device.platform == PlatformChoices.EOS
        and device.transport == Device.Transport.NAPALM
    ):
        return None
    from configmanager.tasks import generate_revision_diff_task

    return generate_revision_diff_task.delay(device.id, revision.id if revision is not None else None)


def update_device_sync_status(device: Device) -> None:
    """Recompute device intended_config and compliance status from its
    intended revision."""
    revision = device.intended_revision
    if revision is None:
        device.intended_config = ""
        device.status = Device.SyncStatus.UNASSIGNED
    else:
        device.intended_config = revision.content
        _, stats = compute_diff(device.running_config, device.intended_config)
        device.status = Device.SyncStatus.OUT_OF_SYNC if stats["has_changes"] else Device.SyncStatus.IN_SYNC
    device.save(update_fields=["intended_config", "status", "updated_at"])
    from .change_control_service import resubmit_approved_change_controls_for_device

    resubmit_approved_change_controls_for_device(device)


def _supersede_pending_tasks(device: Device) -> None:
    """Mark any standalone pending tasks for this device as superseded."""
    Task.objects.filter(
        device=device,
        status=Task.Status.PENDING,
        change_control__isnull=True,
    ).update(status=Task.Status.SUPERSEDED)


@transaction.atomic
def create_task_for_device(
    device: Device,
    user=None,
    action: str = Task.Action.APPLY_CONFIGLET,
    description: str = "",
    proposed_override: str | None = None,
    revision: ConfigurationRevision | None = None,
) -> Task:
    """
    Create a deployment task for a device with computed unified diff and stats.
    Supersedes previous standalone pending tasks on the same device.
    The proposed config is the given revision's content, the device's intended
    revision content, or the explicit override.
    """
    _supersede_pending_tasks(device)

    if revision is None:
        revision = device.intended_revision

    previous_config = device.running_config or ""
    if proposed_override is not None:
        proposed_config = proposed_override
    elif revision is not None:
        proposed_config = revision.content
    else:
        proposed_config = ""

    version = revision.version if revision is not None else None
    diff_text, diff_stats = compute_diff(
        previous_config,
        proposed_config,
        from_label=f"{device.hostname}:running-config",
        to_label=f"{device.hostname}:v{version}" if version is not None else f"{device.hostname}:baseline",
    )

    if not description:
        if action == Task.Action.REMOVE_CONFIGLET:
            description = f"Remove configuration from {device.hostname}"
        elif action == Task.Action.ROLLBACK:
            description = f"Configuration rollback on {device.hostname}"
        elif version is not None:
            description = f"Apply revision v{version} on {device.hostname}"
        else:
            description = f"Configuration update on {device.hostname}"

    task = Task.objects.create(
        device=device,
        revision=revision,
        revision_version=version,
        action=action,
        status=Task.Status.PENDING,
        description=description,
        previous_config=previous_config,
        proposed_config=proposed_config,
        diff_unified=diff_text,
        diff_stats=diff_stats,
        created_by=user,
    )
    return task


@transaction.atomic
def promote_revision_to_intended(device: Device, revision: ConfigurationRevision, user=None) -> list[Task]:
    """Promote a device revision as the device's intended configuration.

    Updates the device's intended config and compliance status, then creates
    the push task for that device.
    """
    if revision.device_id != device.id:
        raise ValueError(f"Revision v{revision.version} does not belong to device '{device.hostname}'.")

    device.intended_revision = revision
    device.save(update_fields=["intended_revision", "updated_at"])
    update_device_sync_status(device)
    task = create_task_for_device(
        device=device,
        revision=revision,
        user=user,
        action=Task.Action.APPLY_CONFIGLET,
        description=f"Promote {device.hostname} v{revision.version} (intended)",
    )
    return [task]


def create_forced_apply_task(device: Device, user=None) -> Task:
    """Create an apply task for the device's intended revision (forced push),
    superseding previous standalone pending tasks."""
    revision = device.intended_revision
    if revision is None:
        raise ValueError(f"Device '{device.hostname}' has no intended revision to apply.")
    update_device_sync_status(device)
    return create_task_for_device(
        device=device,
        revision=revision,
        user=user,
        action=Task.Action.APPLY_CONFIGLET,
        description=f"Apply intended {device.hostname} v{revision.version} (forced)",
    )


def refresh_task_diff(task: Task) -> tuple[Task, bool, str]:
    """Fetch fresh running-config from device driver and recompute task diff."""
    driver = get_driver(task.device)
    res = driver.get_running_config()
    if not res.success:
        return task, False, res.error or res.message

    task.device.running_config = res.running_config
    task.device.save(update_fields=["running_config", "updated_at"])
    update_device_sync_status(task.device)

    task.previous_config = res.running_config
    to_label = (
        f"{task.device.hostname}:v{task.revision_version}"
        if task.revision_version is not None
        else f"{task.device.hostname}:proposed"
    )
    diff_text, diff_stats = compute_diff(
        task.previous_config,
        task.proposed_config,
        from_label=f"{task.device.hostname}:running-config",
        to_label=to_label,
    )
    task.diff_unified = diff_text
    task.diff_stats = diff_stats
    task.save(update_fields=["previous_config", "diff_unified", "diff_stats", "updated_at"])
    broadcast_task_status(task)
    return task, True, res.message
