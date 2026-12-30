import logging

from django.conf import settings

from ncm_project.celery import app as celery_app

logger = logging.getLogger(__name__)


def _unavailable_overview() -> dict:
    return {
        "available": False,
        "workers": [],
        "tasks": [],
        "error": "Celery workers are unavailable.",
        "warnings": [],
    }


def _as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _inspect_call(inspector, method: str, warnings: list[str]):
    try:
        result = getattr(inspector, method)()
    except Exception:
        logger.warning("Celery inspect %s failed", method)
        warnings.append(method)
        return None
    if not isinstance(result, dict):
        warnings.append(method)
        return None
    return result


def _normalize_task(request, worker: str, state: str, eta=None) -> dict:
    request = _as_dict(request)
    delivery_info = _as_dict(request.get("delivery_info"))
    task_eta = eta or request.get("eta") or request.get("Eta")
    if task_eta is not None and not isinstance(task_eta, str):
        task_eta = str(task_eta)
    queue = request.get("queue") or delivery_info.get("routing_key")
    return {
        "id": str(request.get("id") or ""),
        "name": str(request.get("name") or "unknown"),
        "worker": worker,
        "state": state,
        "eta": task_eta,
        "retries": request.get("retries") or 0,
        "queue": str(queue) if queue is not None else None,
    }


def _worker_from_stats(name: str, stat: dict, online: bool, active: list, reserved: list, scheduled: list) -> dict:
    stat = _as_dict(stat)
    pool = stat.get("pool")
    pool_name = "unknown"
    concurrency = stat.get("concurrency")
    if isinstance(pool, dict):
        pool_name = pool.get("implementation") or pool.get("name") or "unknown"
        concurrency = pool.get("max-concurrency", concurrency)
        processes = pool.get("processes")
        if concurrency is None and isinstance(processes, list):
            concurrency = len(processes)
    elif pool:
        pool_name = str(pool)
    return {
        "name": name,
        "status": "online" if online else "unknown",
        "pool": str(pool_name),
        "concurrency": concurrency,
        "active_tasks": len(active),
        "reserved_tasks": len(reserved),
        "scheduled_tasks": len(scheduled),
        "uptime": stat.get("uptime"),
        "pid": stat.get("pid"),
    }


def get_celery_overview() -> dict:
    """Return worker and live task information using Celery inspect."""
    try:
        inspector = celery_app.control.inspect(timeout=getattr(settings, "CELERY_INSPECT_TIMEOUT", 2))
        ping = inspector.ping()
    except Exception:
        logger.warning("Celery inspect ping failed")
        return _unavailable_overview()
    if not isinstance(ping, dict) or not ping:
        return _unavailable_overview()

    warnings: list[str] = []
    stats = _inspect_call(inspector, "stats", warnings) or {}
    active = _inspect_call(inspector, "active", warnings) or {}
    reserved = _inspect_call(inspector, "reserved", warnings) or {}
    scheduled = _inspect_call(inspector, "scheduled", warnings) or {}

    worker_names = set(ping) | set(stats) | set(active) | set(reserved) | set(scheduled)
    workers = []
    tasks = []
    for name in sorted(worker_names):
        active_tasks = _as_list(active.get(name))
        reserved_tasks = _as_list(reserved.get(name))
        scheduled_tasks = _as_list(scheduled.get(name))
        workers.append(
            _worker_from_stats(name, stats.get(name), name in ping, active_tasks, reserved_tasks, scheduled_tasks)
        )
        for request in active_tasks:
            tasks.append(_normalize_task(request, name, "active"))
        for request in reserved_tasks:
            tasks.append(_normalize_task(request, name, "reserved"))
        for item in scheduled_tasks:
            if isinstance(item, dict):
                tasks.append(_normalize_task(item.get("request"), name, "scheduled", item.get("eta")))

    tasks.sort(key=lambda task: (task["worker"], task["state"], task["name"], task["id"]))
    return {
        "available": True,
        "workers": workers,
        "tasks": tasks,
        "error": None,
        "warnings": warnings,
    }
