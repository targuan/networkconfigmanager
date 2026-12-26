import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def _send_group(group_name: str, event_name: str, payload: dict) -> None:
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            group_name,
            {
                "type": event_name,
                "payload": payload,
            },
        )
    except Exception:
        # Never fail network automation workflows if the WebSocket broker is temporarily unavailable.
        logger.warning("Failed to broadcast %s to channel group %s", event_name, group_name, exc_info=True)


def broadcast_task_status(task, event_type: str = "task_status") -> None:
    payload = {
        "type": event_type,
        "task_id": task.id,
        "change_control_id": task.change_control_id,
        "device_id": task.device_id,
        "device_hostname": task.device.hostname if task.device_id else "",
        "status": task.status,
        "status_display": task.get_status_display(),
        "execution_log": task.execution_log or "",
        "error_message": task.error_message or "",
        "diff_stats": task.diff_stats or {},
        "executed_at": task.executed_at.isoformat() if task.executed_at else None,
    }
    _send_group("tasks_all", "task_event", payload)
    _send_group(f"task_{task.id}", "task_event", payload)
    if task.change_control_id:
        _send_group(f"cc_{task.change_control_id}", "task_event", payload)


def broadcast_task_log(task, log_chunk: str) -> None:
    if not log_chunk:
        return
    payload = {
        "type": "task_log",
        "task_id": task.id,
        "change_control_id": task.change_control_id,
        "device_hostname": task.device.hostname if task.device_id else "",
        "log_chunk": log_chunk,
        "execution_log": task.execution_log or "",
    }
    _send_group("tasks_all", "task_event", payload)
    _send_group(f"task_{task.id}", "task_event", payload)
    if task.change_control_id:
        _send_group(f"cc_{task.change_control_id}", "task_event", payload)


def broadcast_cc_status(cc, event_type: str = "cc_status", message: str = "") -> None:
    payload = {
        "type": event_type,
        "change_control_id": cc.id,
        "status": cc.status,
        "status_display": cc.get_status_display(),
        "celery_task_id": cc.celery_task_id or "",
        "message": message,
    }
    _send_group(f"cc_{cc.id}", "cc_event", payload)
    _send_group("tasks_all", "task_event", payload)
