from celery.result import AsyncResult
from django.db.models import Count
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView

from .drivers.factory import get_driver
from .models import (
    ChangeControl,
    Configlet,
    ConfigletRevision,
    Device,
    Role,
    RunningConfigSnapshot,
    Task,
    User,
)
from .permissions import (
    IsAdminRole,
    IsApproverOrAdmin,
    IsOperatorOrAdmin,
    IsOperatorOrAdminOrReadOnly,
)
from .serializers import (
    ChangeControlDetailSerializer,
    ChangeControlListSerializer,
    ConfigletRevisionSerializer,
    ConfigletSerializer,
    CustomTokenObtainPairSerializer,
    DeviceSerializer,
    RoleSerializer,
    TaskDetailSerializer,
    TaskListSerializer,
    UserSerializer,
)
from .services.change_control_service import (
    ChangeControlError,
    add_tasks_to_change_control,
    approve_change_control,
    cancel_change_control,
    create_change_control,
    queue_change_control_execution,
    reject_change_control,
    remove_task_from_change_control,
    submit_change_control,
)
from .services.diff_engine import compute_diff, compute_side_by_side
from .services.task_service import (
    assign_configlet_to_device,
    create_task_for_device,
    promote_revision_to_intended,
    refresh_task_diff,
    update_device_sync_status,
)


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    return Response({"status": "ok", "service": "networkconfigmanager"})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def job_status(request, task_id: str):
    result = AsyncResult(task_id)
    payload = {
        "task_id": task_id,
        "state": result.state,
        "ready": result.ready(),
        "successful": result.successful() if result.ready() else None,
    }
    if result.ready():
        if result.successful():
            payload["result"] = result.result
        else:
            payload["error"] = str(result.result)
    return Response(payload)


class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def current_user(request):
    return Response(UserSerializer(request.user).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_stats(request):
    devices_qs = Device.objects.all()
    tasks_qs = Task.objects.all()
    cc_qs = ChangeControl.objects.all()

    devices_by_platform = {
        row["platform"]: row["count"] for row in devices_qs.values("platform").annotate(count=Count("id"))
    }
    devices_by_status = {row["status"]: row["count"] for row in devices_qs.values("status").annotate(count=Count("id"))}
    tasks_by_status = {row["status"]: row["count"] for row in tasks_qs.values("status").annotate(count=Count("id"))}
    cc_by_status = {row["status"]: row["count"] for row in cc_qs.values("status").annotate(count=Count("id"))}

    recent_tasks = TaskListSerializer(
        tasks_qs.select_related("device", "change_control", "created_by")[:6], many=True
    ).data
    recent_ccs = ChangeControlListSerializer(
        cc_qs.select_related("created_by", "submitted_by", "reviewed_by", "executed_by")[:6],
        many=True,
    ).data

    return Response(
        {
            "totals": {
                "devices": devices_qs.count(),
                "configlets": Configlet.objects.count(),
                "pending_tasks": tasks_qs.filter(status=Task.Status.PENDING).count(),
                "pending_approval_ccs": cc_qs.filter(status=ChangeControl.Status.PENDING_APPROVAL).count(),
                "approved_ccs": cc_qs.filter(status=ChangeControl.Status.APPROVED).count(),
                "out_of_sync_devices": devices_qs.filter(status=Device.SyncStatus.OUT_OF_SYNC).count(),
                "in_sync_devices": devices_qs.filter(status=Device.SyncStatus.IN_SYNC).count(),
            },
            "devices_by_platform": devices_by_platform,
            "devices_by_status": devices_by_status,
            "tasks_by_status": tasks_by_status,
            "cc_by_status": cc_by_status,
            "recent_tasks": recent_tasks,
            "recent_change_controls": recent_ccs,
        }
    )


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by("username")
    serializer_class = UserSerializer
    permission_classes = [IsAdminRole]
    http_method_names = ["get", "post", "patch", "head", "options"]
    search_fields = ["username", "email", "first_name", "last_name"]


class RoleViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_classes = [IsAdminRole]
    pagination_class = None


class ConfigletViewSet(viewsets.ModelViewSet):
    queryset = Configlet.objects.all()
    serializer_class = ConfigletSerializer
    permission_classes = [IsOperatorOrAdminOrReadOnly]
    filterset_fields = ["platform"]
    search_fields = ["name", "description", "platform", "revisions__content"]
    ordering_fields = ["name"]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = serializer.validated_data.pop("comment", "Initial creation")
        content = serializer.validated_data.pop("content", "")
        configlet = serializer.save()
        revision = ConfigletRevision.objects.create(
            configlet=configlet,
            version=1,
            content=content,
            comment=comment or "Initial creation",
            author=request.user,
        )
        # The initial revision becomes the intended baseline (no push task).
        configlet.intended_revision = revision
        configlet.save(update_fields=["intended_revision"])
        headers = self.get_success_headers(serializer.data)
        return Response(ConfigletSerializer(configlet).data, status=status.HTTP_201_CREATED, headers=headers)

    def update(self, request, *args, **kwargs):
        if "content" in request.data:
            return Response(
                {
                    "detail": "Content changes must go through the revisions endpoint: POST /api/configlets/<id>/revisions/."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=["get", "post"])
    def revisions(self, request, pk=None):
        configlet = self.get_object()
        if request.method == "POST":
            content = request.data.get("content")
            if content is None:
                return Response({"detail": "content is required."}, status=status.HTTP_400_BAD_REQUEST)
            latest = configlet.revisions.order_by("-version").first()
            version = (latest.version if latest else 0) + 1
            revision = ConfigletRevision.objects.create(
                configlet=configlet,
                version=version,
                content=content,
                comment=request.data.get("comment", "") or f"Update v{version}",
                author=request.user,
            )
            return Response(ConfigletRevisionSerializer(revision).data, status=status.HTTP_201_CREATED)
        revs = configlet.revisions.select_related("author", "configlet").all()
        return Response(ConfigletRevisionSerializer(revs, many=True).data)

    @action(detail=True, methods=["post"], url_path="promote-revision", permission_classes=[IsOperatorOrAdmin])
    def promote_revision(self, request, pk=None):
        configlet = self.get_object()
        try:
            revision = configlet.revisions.get(pk=request.data.get("revision_id"))
        except ConfigletRevision.DoesNotExist:
            return Response({"detail": "Revision not found for this configlet."}, status=status.HTTP_404_NOT_FOUND)
        created_tasks = promote_revision_to_intended(configlet, revision, user=request.user)
        return Response(
            {
                "configlet": ConfigletSerializer(configlet).data,
                "created_task_ids": [t.id for t in created_tasks],
                "created_tasks": [TaskDetailSerializer(t).data for t in created_tasks],
            }
        )

    @action(detail=True, methods=["get"], url_path="revisions/diff")
    def revisions_diff(self, request, pk=None):
        configlet = self.get_object()
        revisions = configlet.revisions.all()
        revision_id = request.query_params.get("revision")
        if revision_id:
            try:
                target = revisions.get(pk=revision_id)
            except ConfigletRevision.DoesNotExist:
                return Response({"detail": "Revision not found for this configlet."}, status=status.HTTP_404_NOT_FOUND)
        else:
            target = configlet.latest_revision
            if target is None:
                return Response({"detail": "This configlet has no revision."}, status=status.HTTP_400_BAD_REQUEST)

        compare = request.query_params.get("compare", "running")
        if compare == "running":
            device = Device.objects.filter(configlet=configlet).first()
            if device is None:
                return Response(
                    {"detail": "No associated device to compare with the running config."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            left_content = device.running_config
            from_label = f"{device.hostname}:running-config"
            compare_label = "running"
        else:
            try:
                base = revisions.get(pk=compare)
            except ConfigletRevision.DoesNotExist:
                return Response(
                    {"detail": "Comparison revision not found for this configlet."}, status=status.HTTP_404_NOT_FOUND
                )
            if base.id == target.id:
                return Response(
                    {"detail": "Choose a different revision to compare."}, status=status.HTTP_400_BAD_REQUEST
                )
            left_content = base.content
            from_label = f"{configlet.name}:v{base.version}"
            compare_label = f"v{base.version}"

        to_label = f"{configlet.name}:v{target.version}"
        diff_unified, diff_stats = compute_diff(left_content, target.content, from_label=from_label, to_label=to_label)
        return Response(
            {
                "configlet_id": configlet.id,
                "revision": ConfigletRevisionSerializer(target).data,
                "compare": compare_label,
                "from_label": from_label,
                "to_label": to_label,
                "diff_unified": diff_unified,
                "diff_stats": diff_stats,
                "diff_rows": compute_side_by_side(left_content, target.content),
            }
        )


class DeviceViewSet(viewsets.ModelViewSet):
    queryset = Device.objects.select_related("configlet")
    serializer_class = DeviceSerializer
    permission_classes = [IsOperatorOrAdminOrReadOnly]
    filterset_fields = ["platform", "connection_mode", "status", "site", "configlet"]
    search_fields = ["hostname", "management_ip", "model", "site", "configlet__name"]
    ordering_fields = ["hostname", "platform", "status", "updated_at"]

    def perform_create(self, serializer):
        device = serializer.save()
        if device.configlet:
            assign_configlet_to_device(device, device.configlet, user=self.request.user)
        else:
            update_device_sync_status(device)

    @action(detail=True, methods=["post"], url_path="assign-configlet", permission_classes=[IsOperatorOrAdmin])
    def assign_configlet(self, request, pk=None):
        device = self.get_object()
        configlet_id = request.data.get("configlet_id")
        configlet = None
        if configlet_id not in (None, "", "null"):
            try:
                configlet = Configlet.objects.get(pk=configlet_id)
            except Configlet.DoesNotExist:
                return Response({"detail": "Configlet not found."}, status=status.HTTP_404_NOT_FOUND)

        try:
            device = assign_configlet_to_device(device, configlet, user=request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        device.refresh_from_db()
        return Response({"device": DeviceSerializer(device).data}, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="test-connection")
    def test_connection(self, request, pk=None):
        device = self.get_object()
        driver = get_driver(device)
        res = driver.test_connection()
        if not res.success:
            device.status = Device.SyncStatus.UNREACHABLE
            device.save(update_fields=["status", "updated_at"])
        return Response(
            {
                "success": res.success,
                "message": res.message,
                "log": res.log,
                "error": res.error,
                "metadata": res.metadata,
            },
            status=status.HTTP_200_OK if res.success else status.HTTP_502_BAD_GATEWAY,
        )

    @action(detail=True, methods=["post"], url_path="sync-running-config", permission_classes=[IsOperatorOrAdmin])
    def sync_running_config(self, request, pk=None):
        device = self.get_object()
        if request.query_params.get("async") in ("1", "true", "yes"):
            from .tasks import sync_device_running_config_task

            async_res = sync_device_running_config_task.delay(device.id)
            return Response(
                {
                    "queued": True,
                    "task_id": async_res.id,
                    "device_id": device.id,
                    "message": "Synchronisation mise en file Celery.",
                },
                status=status.HTTP_202_ACCEPTED,
            )

        driver = get_driver(device)
        res = driver.get_running_config()
        if not res.success:
            device.status = Device.SyncStatus.UNREACHABLE
            device.save(update_fields=["status", "updated_at"])
            return Response(
                {"success": False, "message": res.message, "error": res.error, "log": res.log},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        device.running_config = res.running_config
        device.last_sync_at = timezone.now()
        device.save(update_fields=["running_config", "last_sync_at", "updated_at"])
        update_device_sync_status(device)
        device.refresh_from_db()
        return Response(
            {
                "success": True,
                "message": res.message,
                "log": res.log,
                "device": DeviceSerializer(device).data,
            }
        )

    @action(detail=True, methods=["get"])
    def diff(self, request, pk=None):
        device = self.get_object()
        diff_unified, diff_stats = compute_diff(
            device.running_config,
            device.intended_config,
            from_label=f"{device.hostname}:running-config",
            to_label=f"{device.hostname}:{device.configlet.name if device.configlet else 'none'}",
        )
        return Response(
            {
                "device_id": device.id,
                "hostname": device.hostname,
                "configlet_name": device.configlet.name if device.configlet else None,
                "diff_unified": diff_unified,
                "diff_stats": diff_stats,
                "diff_rows": compute_side_by_side(device.running_config, device.intended_config),
            }
        )

    @action(detail=True, methods=["get"], url_path="config-history")
    def config_history(self, request, pk=None):
        device = self.get_object()
        snapshot_id = request.query_params.get("snapshot_id")
        if snapshot_id:
            try:
                snap = device.config_snapshots.get(pk=snapshot_id)
            except RunningConfigSnapshot.DoesNotExist:
                return Response(
                    {"detail": "Snapshot not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            other_content = device.running_config
            other_label = f"{device.hostname}:running-config"
            compare_with = request.query_params.get("compare_with")
            if compare_with:
                try:
                    other = device.config_snapshots.get(pk=compare_with)
                except RunningConfigSnapshot.DoesNotExist:
                    return Response(
                        {"detail": "Comparison snapshot not found."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                other_content = other.content
                other_label = f"snapshot-{other.id}"
            diff_unified, diff_stats = compute_diff(
                other_content,
                snap.content,
                from_label=other_label,
                to_label=f"snapshot-{snap.id}",
            )
            return Response(
                {
                    "snapshot": {
                        "id": snap.id,
                        "captured_at": snap.captured_at,
                        "source": snap.source,
                        "source_display": snap.get_source_display(),
                        "content": snap.content,
                    },
                    "compare_label": other_label,
                    "diff_unified": diff_unified,
                    "diff_stats": diff_stats,
                    "diff_rows": compute_side_by_side(other_content, snap.content),
                }
            )
        snapshots = device.config_snapshots.all()[:50]
        return Response(
            {
                "snapshots": [
                    {
                        "id": s.id,
                        "captured_at": s.captured_at,
                        "source": s.source,
                        "source_display": s.get_source_display(),
                    }
                    for s in snapshots
                ]
            }
        )


class TaskViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Task.objects.select_related("device", "configlet", "change_control", "created_by")
    filterset_fields = ["status", "action", "device", "configlet", "change_control"]
    search_fields = ["description", "device__hostname", "configlet_name"]
    ordering_fields = ["created_at", "updated_at", "status"]

    def get_queryset(self):
        qs = super().get_queryset()
        platform = self.request.query_params.get("platform")
        if platform:
            qs = qs.filter(device__platform=platform)
        unassigned = self.request.query_params.get("unassigned")
        if unassigned in ("1", "true", "yes"):
            qs = qs.filter(status=Task.Status.PENDING, change_control__isnull=True)
        return qs

    def get_serializer_class(self):
        if self.action == "retrieve":
            return TaskDetailSerializer
        return TaskListSerializer

    @action(detail=True, methods=["post"], url_path="refresh-diff", permission_classes=[IsOperatorOrAdmin])
    def refresh_diff(self, request, pk=None):
        task = self.get_object()
        if task.status not in (Task.Status.PENDING, Task.Status.IN_CHANGE_CONTROL):
            return Response(
                {"detail": "The diff can only be recalculated for a non-executed task."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if request.query_params.get("async") in ("1", "true", "yes"):
            from .tasks import refresh_task_diff_task

            async_res = refresh_task_diff_task.delay(task.id)
            return Response(
                {
                    "queued": True,
                    "task_id": async_res.id,
                    "ncm_task_id": task.id,
                    "message": "Recalcul du diff mis en file Celery.",
                },
                status=status.HTTP_202_ACCEPTED,
            )
        task, ok, message = refresh_task_diff(task)
        if not ok:
            return Response({"detail": message}, status=status.HTTP_502_BAD_GATEWAY)
        return Response(TaskDetailSerializer(task).data)

    @action(detail=True, methods=["post"], permission_classes=[IsOperatorOrAdmin])
    def cancel(self, request, pk=None):
        task = self.get_object()
        if task.status != Task.Status.PENDING or task.change_control_id is not None:
            return Response(
                {"detail": "Only a pending task (outside a Change Control) can be cancelled."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        task.status = Task.Status.CANCELLED
        task.save(update_fields=["status", "updated_at"])
        return Response(TaskDetailSerializer(task).data)

    @action(detail=True, methods=["post"], permission_classes=[IsOperatorOrAdmin])
    def rollback(self, request, pk=None):
        source_task = self.get_object()
        if source_task.status != Task.Status.COMPLETED:
            return Response(
                {"detail": "Rollback is only available on a completed task."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rollback_task = create_task_for_device(
            device=source_task.device,
            configlet=None,
            user=request.user,
            action=Task.Action.ROLLBACK,
            description=f"Rollback following task #{source_task.id} on {source_task.device.hostname}",
            proposed_override=source_task.previous_config,
        )
        return Response(TaskDetailSerializer(rollback_task).data, status=status.HTTP_201_CREATED)


class ChangeControlViewSet(viewsets.ModelViewSet):
    queryset = ChangeControl.objects.select_related(
        "created_by", "submitted_by", "reviewed_by", "executed_by"
    ).prefetch_related("tasks__device", "tasks__configlet", "events__actor")
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status"]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "updated_at", "status"]

    def get_serializer_class(self):
        if self.action in ("retrieve", "create", "update", "partial_update"):
            return ChangeControlDetailSerializer
        return ChangeControlListSerializer

    def create(self, request, *args, **kwargs):
        if not request.user.can_edit_config:
            return Response(
                {"detail": "Only an Operator or Administrator can create a Change Control."},
                status=status.HTTP_403_FORBIDDEN,
            )
        title = (request.data.get("title") or "").strip()
        if not title:
            return Response({"detail": "Change Control title is required."}, status=status.HTTP_400_BAD_REQUEST)
        description = request.data.get("description", "")
        task_ids = request.data.get("task_ids") or []
        if not isinstance(task_ids, list):
            return Response({"detail": "task_ids must be a list."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            cc = create_change_control(title=title, description=description, task_ids=task_ids, user=request.user)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            ChangeControlDetailSerializer(cc, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        cc = self.get_object()
        if cc.status != ChangeControl.Status.DRAFT:
            return Response(
                {"detail": "Only a draft Change Control can be modified."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="add-tasks", permission_classes=[IsOperatorOrAdmin])
    def add_tasks(self, request, pk=None):
        cc = self.get_object()
        task_ids = request.data.get("task_ids") or []
        if not task_ids:
            return Response({"detail": "Please provide at least one task."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            add_tasks_to_change_control(cc, task_ids, request.user)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        cc.refresh_from_db()
        return Response(ChangeControlDetailSerializer(cc, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="remove-task", permission_classes=[IsOperatorOrAdmin])
    def remove_task(self, request, pk=None):
        cc = self.get_object()
        task_id = request.data.get("task_id")
        try:
            task = Task.objects.get(pk=task_id)
        except Task.DoesNotExist:
            return Response({"detail": "Task not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            remove_task_from_change_control(cc, task, request.user)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        cc.refresh_from_db()
        return Response(ChangeControlDetailSerializer(cc, context={"request": request}).data)

    @action(detail=True, methods=["post"], permission_classes=[IsOperatorOrAdmin])
    def submit(self, request, pk=None):
        cc = self.get_object()
        try:
            cc = submit_change_control(cc, request.user)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ChangeControlDetailSerializer(cc, context={"request": request}).data)

    @action(detail=True, methods=["post"], permission_classes=[IsApproverOrAdmin])
    def approve(self, request, pk=None):
        cc = self.get_object()
        comment = request.data.get("comment", "")
        try:
            cc = approve_change_control(cc, request.user, comment=comment)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ChangeControlDetailSerializer(cc, context={"request": request}).data)

    @action(detail=True, methods=["post"], permission_classes=[IsApproverOrAdmin])
    def reject(self, request, pk=None):
        cc = self.get_object()
        comment = request.data.get("comment", "")
        try:
            cc = reject_change_control(cc, request.user, comment=comment)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ChangeControlDetailSerializer(cc, context={"request": request}).data)

    @action(detail=True, methods=["post"], permission_classes=[IsApproverOrAdmin])
    def execute(self, request, pk=None):
        cc = self.get_object()
        try:
            cc = queue_change_control_execution(cc, request.user)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        cc.refresh_from_db()
        return Response(
            ChangeControlDetailSerializer(cc, context={"request": request}).data,
            status=status.HTTP_202_ACCEPTED,
        )

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def cancel(self, request, pk=None):
        cc = self.get_object()
        operator_only = request.user.has_role("operator") and not request.user.has_role("approver", "admin")
        if operator_only and cc.created_by_id != request.user.id:
            return Response(
                {"detail": "You can only cancel your own Change Controls."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            cc = cancel_change_control(cc, request.user)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ChangeControlDetailSerializer(cc, context={"request": request}).data)


@api_view(["GET"])
def search_view(request):
    """Global search across indexed objects (Elasticsearch with SQL fallback)."""
    from .services.search_service import SEARCH_TYPES, search

    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        return Response({"detail": "Query must be at least 2 characters."}, status=status.HTTP_400_BAD_REQUEST)
    requested = [t for t in request.query_params.get("types", "").split(",") if t]
    types = [t for t in requested if t in SEARCH_TYPES] or list(SEARCH_TYPES)
    try:
        page = max(1, int(request.query_params.get("page", 1)))
        page_size = min(50, max(1, int(request.query_params.get("page_size", 20))))
    except ValueError:
        return Response({"detail": "Invalid pagination parameters."}, status=status.HTTP_400_BAD_REQUEST)
    return Response(search(query, types, page=page, page_size=page_size))


@api_view(["POST"])
@permission_classes([IsOperatorOrAdmin])
def bulk_apply_intended_view(request):
    """Create apply_configlet tasks for a list of devices (forced push of the
    configlet intended revision). Devices without an assignable intended
    revision are skipped with a reason."""
    from .services.task_service import create_forced_apply_task

    device_ids = request.data.get("device_ids", [])
    if not isinstance(device_ids, list) or not device_ids:
        return Response({"detail": "device_ids must be a non-empty list."}, status=status.HTTP_400_BAD_REQUEST)
    created = []
    skipped = []
    for device_id in device_ids:
        device = Device.objects.select_related("configlet").filter(pk=device_id).first()
        if device is None:
            skipped.append({"device_id": device_id, "reason": "Device not found."})
            continue
        try:
            task = create_forced_apply_task(device, user=request.user)
            created.append({"device_id": device.id, "hostname": device.hostname, "task_id": task.id})
        except ValueError as exc:
            skipped.append({"device_id": device.id, "hostname": device.hostname, "reason": str(exc)})
    return Response({"created": created, "skipped": skipped})
