"""Custom Prometheus metrics for NetCM observability.

Exposed on the /metrics endpoint through django-prometheus.
"""

from prometheus_client import Counter, Gauge

TASKS_STARTED = Counter(
    "ncm_tasks_started_total",
    "Total des tâches asynchrones démarrées (Celery).",
    ["task_type"],
)
TASKS_COMPLETED = Counter(
    "ncm_tasks_completed_total",
    "Total des tâches asynchrones terminées avec succès.",
    ["task_type"],
)
TASKS_FAILED = Counter(
    "ncm_tasks_failed_total",
    "Total des tâches asynchrones en échec.",
    ["task_type"],
)

WS_CONNECTIONS = Gauge(
    "ncm_websocket_connections",
    "Nombre de connexions WebSocket actives.",
    ["consumer"],
)
WS_MESSAGES = Counter(
    "ncm_websocket_messages_total",
    "Total des messages WebSocket envoyés aux clients.",
    ["consumer", "event_type"],
)

# Prometheus n'expose les metrics à labels qu'après création d'une série :
# pre-initialize all known label combinations so they appear from startup.
for _task_type in ("change_control", "sync_running_config", "refresh_diff"):
    TASKS_STARTED.labels(task_type=_task_type)
    TASKS_COMPLETED.labels(task_type=_task_type)
    TASKS_FAILED.labels(task_type=_task_type)

for _consumer in ("tasks", "change_control"):
    WS_CONNECTIONS.labels(consumer=_consumer)
    for _event_type in ("task_status", "task_log", "cc_status", "cc_finished"):
        WS_MESSAGES.labels(consumer=_consumer, event_type=_event_type)

DRIFTS_DETECTED = Counter(
    "ncm_drifts_detected_total",
    "Total des nouvelles dérives détectées par la synchronisation proactive.",
)
