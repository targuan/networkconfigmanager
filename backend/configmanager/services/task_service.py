from django.db import transaction

from configmanager.drivers.factory import get_driver
from configmanager.models import Configlet, Device, Task

from .diff_engine import compute_diff
from .realtime import broadcast_task_status


def update_device_sync_status(device: Device) -> None:
    """Recompute device intended_config and compliance status."""
    if device.configlet is None:
        device.intended_config = ""
        device.status = Device.SyncStatus.UNASSIGNED
    else:
        device.intended_config = device.configlet.content
        _, stats = compute_diff(device.running_config, device.intended_config)
        device.status = Device.SyncStatus.OUT_OF_SYNC if stats["has_changes"] else Device.SyncStatus.IN_SYNC
    device.save(update_fields=["intended_config", "status", "updated_at"])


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
    configlet: Configlet | None,
    user=None,
    action: str = Task.Action.APPLY_CONFIGLET,
    description: str = "",
    proposed_override: str | None = None,
) -> Task:
    """
    Create a deployment task for a device with computed unified diff and stats.
    Supersedes previous standalone pending tasks on the same device.
    """
    _supersede_pending_tasks(device)

    previous_config = device.running_config or ""
    if proposed_override is not None:
        proposed_config = proposed_override
    elif configlet is not None:
        proposed_config = configlet.content or ""
    else:
        proposed_config = ""

    diff_text, diff_stats = compute_diff(
        previous_config,
        proposed_config,
        from_label=f"{device.hostname}:running-config",
        to_label=f"{device.hostname}:{configlet.name if configlet else 'baseline'}",
    )

    if not description:
        if action == Task.Action.REMOVE_CONFIGLET:
            description = f"Remove configlet from {device.hostname}"
        elif action == Task.Action.ROLLBACK:
            description = f"Configuration rollback on {device.hostname}"
        elif configlet:
            description = f"Apply {configlet.name} (v{configlet.version}) on {device.hostname}"
        else:
            description = f"Configuration update on {device.hostname}"

    task = Task.objects.create(
        device=device,
        configlet=configlet,
        configlet_name=configlet.name if configlet else "",
        configlet_version=configlet.version if configlet else None,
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
def assign_configlet_to_device(device: Device, configlet: Configlet | None, user=None) -> Task:
    """Assign (or unassign) a configlet on a device and automatically create a Task.

    Association is one-to-one: a configlet can be linked to at most one device.
    """
    if configlet is not None and configlet.platform not in (Configlet.TargetPlatform.ANY, device.platform):
        raise ValueError(
            f"Configlet '{configlet.name}' ({configlet.get_platform_display()}) "
            f"is incompatible with device '{device.hostname}' ({device.get_platform_display()})."
        )
    if configlet is not None:
        already_assigned = Device.objects.filter(configlet=configlet).exclude(pk=device.pk).first()
        if already_assigned is not None:
            raise ValueError(
                f"Configlet '{configlet.name}' is already assigned to device "
                f"'{already_assigned.hostname}'. Unassign it there first."
            )

    device.configlet = configlet
    device.save(update_fields=["configlet", "updated_at"])
    update_device_sync_status(device)

    action = Task.Action.APPLY_CONFIGLET if configlet is not None else Task.Action.REMOVE_CONFIGLET
    return create_task_for_device(device=device, configlet=configlet, user=user, action=action)


@transaction.atomic
def handle_configlet_updated(configlet: Configlet, user=None, comment: str = "") -> list[Task]:
    """
    When a configlet's content is updated, create a Task with a fresh diff for every
    device currently associated with this configlet.
    """
    affected_devices = list(Device.objects.filter(configlet=configlet))
    created_tasks: list[Task] = []
    for device in affected_devices:
        update_device_sync_status(device)
        desc = f"Configlet update {configlet.name} (v{configlet.version}) on {device.hostname}"
        if comment:
            desc = f"{desc} — {comment}"[:255]
        task = create_task_for_device(
            device=device,
            configlet=configlet,
            user=user,
            action=Task.Action.APPLY_CONFIGLET,
            description=desc,
        )
        created_tasks.append(task)
    return created_tasks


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
    diff_text, diff_stats = compute_diff(
        task.previous_config,
        task.proposed_config,
        from_label=f"{task.device.hostname}:running-config",
        to_label=f"{task.device.hostname}:{task.configlet_name or 'proposed'}",
    )
    task.diff_unified = diff_text
    task.diff_stats = diff_stats
    task.save(update_fields=["previous_config", "diff_unified", "diff_stats", "updated_at"])
    broadcast_task_status(task)
    return task, True, res.message
