import logging

from django.conf import settings
from elasticsearch import Elasticsearch

from configmanager.models import ChangeControl, Configlet, Device, Task

logger = logging.getLogger(__name__)

SEARCH_TYPES = ("devices", "configlets", "tasks", "changeControls")

INDICES = {
    "devices": "ncm_devices",
    "configlets": "ncm_configlets",
    "tasks": "ncm_tasks",
    "changeControls": "ncm_change_controls",
}

SEARCH_FIELDS = {
    "devices": ["hostname", "management_ip", "model", "site", "platform", "configlet_name"],
    "configlets": ["name", "description", "platform", "content"],
    "tasks": ["description", "device_hostname", "configlet_name"],
    "changeControls": ["title", "description"],
}


def get_es_client() -> Elasticsearch | None:
    url = getattr(settings, "ELASTICSEARCH_URL", "")
    if not url:
        return None
    return Elasticsearch(url, request_timeout=5)


def _mappings(search_type: str) -> dict:
    properties = {field: {"type": "text"} for field in SEARCH_FIELDS[search_type]}
    properties["label"] = {"type": "keyword"}
    properties["detail"] = {"type": "keyword"}
    return {"properties": properties}


def _ensure_index(client: Elasticsearch, search_type: str) -> None:
    index = INDICES[search_type]
    if not client.indices.exists(index=index):
        client.indices.create(index=index, mappings=_mappings(search_type))


def _index_doc(client: Elasticsearch, search_type: str, doc_id: int, document: dict) -> None:
    _ensure_index(client, search_type)
    client.index(index=INDICES[search_type], id=str(doc_id), document=document)


def delete_document(search_type: str, doc_id: int) -> None:
    from elasticsearch.exceptions import NotFoundError

    client = get_es_client()
    if client is None:
        return
    try:
        client.delete(index=INDICES[search_type], id=str(doc_id))
    except NotFoundError:
        pass
    except Exception:
        logger.warning("Elasticsearch delete failed for %s %s", search_type, doc_id, exc_info=True)


def device_document(device: Device) -> dict:
    return {
        "hostname": device.hostname,
        "management_ip": device.management_ip,
        "model": device.model,
        "site": device.site,
        "platform": device.platform,
        "configlet_name": device.configlet.name if device.configlet else "",
        "label": device.hostname,
        "detail": device.management_ip,
    }


def configlet_document(configlet: Configlet) -> dict:
    return {
        "name": configlet.name,
        "description": configlet.description,
        "platform": configlet.platform,
        "content": configlet.content,
        "label": configlet.name,
        "detail": f"v{configlet.version} · {configlet.get_platform_display()}",
    }


def task_document(task: Task) -> dict:
    return {
        "description": task.description,
        "device_hostname": task.device.hostname,
        "configlet_name": task.configlet_name,
        "status": task.status,
        "label": f"#{task.id}",
        "detail": task.device.hostname,
    }


def change_control_document(cc: ChangeControl) -> dict:
    return {
        "title": cc.title,
        "description": cc.description,
        "status": cc.status,
        "label": f"CC-{cc.id}",
        "detail": cc.title,
    }


def index_device(device_id: int) -> None:
    client = get_es_client()
    if client is None:
        return
    device = Device.objects.select_related("configlet").filter(pk=device_id).first()
    if device is not None:
        try:
            _index_doc(client, "devices", device.id, device_document(device))
        except Exception:
            logger.warning("Elasticsearch indexing failed for device %s", device_id, exc_info=True)


def index_configlet(configlet_id: int) -> None:
    client = get_es_client()
    if client is None:
        return
    configlet = Configlet.objects.filter(pk=configlet_id).first()
    if configlet is not None:
        try:
            _index_doc(client, "configlets", configlet.id, configlet_document(configlet))
        except Exception:
            logger.warning("Elasticsearch indexing failed for configlet %s", configlet_id, exc_info=True)


def index_task(task_id: int) -> None:
    client = get_es_client()
    if client is None:
        return
    task = Task.objects.select_related("device").filter(pk=task_id).first()
    if task is not None:
        try:
            _index_doc(client, "tasks", task.id, task_document(task))
        except Exception:
            logger.warning("Elasticsearch indexing failed for task %s", task_id, exc_info=True)


def index_change_control(cc_id: int) -> None:
    client = get_es_client()
    if client is None:
        return
    cc = ChangeControl.objects.filter(pk=cc_id).first()
    if cc is not None:
        try:
            _index_doc(client, "changeControls", cc.id, change_control_document(cc))
        except Exception:
            logger.warning("Elasticsearch indexing failed for change control %s", cc_id, exc_info=True)


def rebuild_all() -> dict:
    """Drop and rebuild every search index from the database."""
    client = get_es_client()
    if client is None:
        raise RuntimeError("ELASTICSEARCH_URL is not configured.")
    counts = {}
    builders = {
        "devices": (Device.objects.select_related("configlet").all(), device_document),
        "configlets": (Configlet.objects.all(), configlet_document),
        "tasks": (Task.objects.select_related("device").all(), task_document),
        "changeControls": (ChangeControl.objects.all(), change_control_document),
    }
    for search_type, (queryset, builder) in builders.items():
        index = INDICES[search_type]
        if client.indices.exists(index=index):
            client.indices.delete(index=index)
        _ensure_index(client, search_type)
        count = 0
        for obj in queryset:
            _index_doc(client, search_type, obj.pk, builder(obj))
            count += 1
        counts[search_type] = count
    return counts


def _es_search(client: Elasticsearch, query: str, types: list, page: int, page_size: int) -> dict:
    groups = []
    total = 0
    for search_type in types:
        _ensure_index(client, search_type)
        response = client.search(
            index=INDICES[search_type],
            query={"multi_match": {"query": query, "fields": SEARCH_FIELDS[search_type]}},
            from_=(page - 1) * page_size,
            size=page_size,
        )
        hits = response["hits"]["hits"]
        results = [
            {
                "id": int(hit["_id"]),
                "label": hit["_source"].get("label", ""),
                "detail": hit["_source"].get("detail", ""),
            }
            for hit in hits
        ]
        group_total = response["hits"]["total"]["value"]
        total += group_total
        groups.append({"type": search_type, "total": group_total, "results": results})
    return {"query": query, "page": page, "page_size": page_size, "total": total, "groups": groups}


def _paged(queryset, page: int, page_size: int):
    count = queryset.count()
    offset = (page - 1) * page_size
    return count, list(queryset[offset : offset + page_size])


def _sql_search(query: str, types: list, page: int, page_size: int) -> dict:
    """Fallback search when Elasticsearch is not configured or unreachable."""
    from django.db.models import Q

    groups = []
    total = 0
    for search_type in types:
        if search_type == "devices":
            qs = (
                Device.objects.filter(
                    Q(hostname__icontains=query)
                    | Q(management_ip__icontains=query)
                    | Q(model__icontains=query)
                    | Q(site__icontains=query)
                    | Q(platform__icontains=query)
                    | Q(configlet__name__icontains=query)
                )
                .select_related("configlet")
                .order_by("hostname")
            )
            count, rows = _paged(qs, page, page_size)
            results = [{"id": d.id, "label": d.hostname, "detail": d.management_ip} for d in rows]
        elif search_type == "configlets":
            qs = (
                Configlet.objects.filter(
                    Q(name__icontains=query)
                    | Q(description__icontains=query)
                    | Q(platform__icontains=query)
                    | Q(revisions__content__icontains=query)
                )
                .distinct()
                .order_by("name")
            )
            count, rows = _paged(qs, page, page_size)
            results = [
                {"id": c.id, "label": c.name, "detail": f"v{c.version} · {c.get_platform_display()}"} for c in rows
            ]
        elif search_type == "tasks":
            qs = (
                Task.objects.filter(
                    Q(description__icontains=query)
                    | Q(device__hostname__icontains=query)
                    | Q(configlet_name__icontains=query)
                )
                .select_related("device")
                .order_by("-id")
            )
            count, rows = _paged(qs, page, page_size)
            results = [{"id": t.id, "label": f"#{t.id}", "detail": t.device.hostname} for t in rows]
        else:
            qs = ChangeControl.objects.filter(Q(title__icontains=query) | Q(description__icontains=query)).order_by(
                "-id"
            )
            count, rows = _paged(qs, page, page_size)
            results = [{"id": cc.id, "label": f"CC-{cc.id}", "detail": cc.title} for cc in rows]
        total += count
        groups.append({"type": search_type, "total": count, "results": results})
    return {"query": query, "page": page, "page_size": page_size, "total": total, "groups": groups}


def search(query: str, types: list, page: int = 1, page_size: int = 20) -> dict:
    client = get_es_client()
    if client is not None:
        try:
            return _es_search(client, query, types, page, page_size)
        except Exception:
            logger.warning("Elasticsearch search failed, falling back to SQL", exc_info=True)
    return _sql_search(query, types, page, page_size)
