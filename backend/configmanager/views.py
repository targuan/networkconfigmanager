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
    TaskDetailSerializer,
    TaskListSerializer,
    UserCreateSerializer,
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
    handle_configlet_updated,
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
    permission_classes = [IsAdminRole]

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        return UserSerializer


class ConfigletViewSet(viewsets.ModelViewSet):
    queryset = Configlet.objects.prefetch_related("devices").select_related("created_by", "updated_by")
    serializer_class = ConfigletSerializer
    permission_classes = [IsOperatorOrAdminOrReadOnly]
    filterset_fields = ["platform"]
    search_fields = ["name", "description", "content", "platform"]
    ordering_fields = ["name", "updated_at", "version"]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = serializer.validated_data.pop("comment", "Création initiale")
        configlet = serializer.save(created_by=request.user, updated_by=request.user, version=1)
        ConfigletRevision.objects.create(
            configlet=configlet,
            version=1,
            content=configlet.content,
            comment=comment or "Création initiale",
            author=request.user,
        )
        headers = self.get_success_headers(serializer.data)
        return Response(ConfigletSerializer(configlet).data, status=status.HTTP_201_CREATED, headers=headers)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        old_content = instance.content

        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        comment = serializer.validated_data.pop("comment", "")

        new_content = serializer.validated_data.get("content", old_content)
        content_changed = new_content != old_content

        if content_changed:
            instance.version += 1
        configlet = serializer.save(updated_by=request.user, version=instance.version)

        created_tasks = []
        if content_changed:
            ConfigletRevision.objects.create(
                configlet=configlet,
                version=configlet.version,
                content=configlet.content,
                comment=comment or f"Mise à jour v{configlet.version}",
                author=request.user,
            )
            created_tasks = handle_configlet_updated(configlet, user=request.user, comment=comment)

        data = ConfigletSerializer(configlet).data
        data["created_tasks_count"] = len(created_tasks)
        data["created_task_ids"] = [t.id for t in created_tasks]
        return Response(data)

    @action(detail=True, methods=["get"])
    def revisions(self, request, pk=None):
        configlet = self.get_object()
        revs = configlet.revisions.select_related("author").all()
        return Response(ConfigletRevisionSerializer(revs, many=True).data)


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
                return Response({"detail": "Configlet introuvable."}, status=status.HTTP_404_NOT_FOUND)

        try:
            task = assign_configlet_to_device(device, configlet, user=request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        device.refresh_from_db()
        return Response(
            {
                "device": DeviceSerializer(device).data,
                "task": TaskDetailSerializer(task).data,
            },
            status=status.HTTP_200_OK,
        )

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
                    {"detail": "Snapshot introuvable."},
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
                        {"detail": "Snapshot de comparaison introuvable."},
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
                {"detail": "Le diff ne peut être recalculé que pour une tâche non exécutée."},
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
        if task.status != Task.Status.PENDING:
            return Response(
                {"detail": "Seule une tâche en attente (hors Change Control) peut être annulée."},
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
                {"detail": "Le rollback n'est disponible que sur une tâche terminée."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rollback_task = create_task_for_device(
            device=source_task.device,
            configlet=None,
            user=request.user,
            action=Task.Action.ROLLBACK,
            description=f"Rollback suite à la tâche #{source_task.id} sur {source_task.device.hostname}",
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
        if request.user.role not in (User.Role.OPERATOR, User.Role.ADMIN) and not request.user.is_superuser:
            return Response(
                {"detail": "Seul un Opérateur ou Administrateur peut créer un Change Control."},
                status=status.HTTP_403_FORBIDDEN,
            )
        title = (request.data.get("title") or "").strip()
        if not title:
            return Response({"detail": "Le titre du Change Control est requis."}, status=status.HTTP_400_BAD_REQUEST)
        description = request.data.get("description", "")
        task_ids = request.data.get("task_ids") or []
        if not isinstance(task_ids, list):
            return Response({"detail": "task_ids doit être une liste."}, status=status.HTTP_400_BAD_REQUEST)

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
                {"detail": "Seul un Change Control en brouillon peut être modifié."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="add-tasks", permission_classes=[IsOperatorOrAdmin])
    def add_tasks(self, request, pk=None):
        cc = self.get_object()
        task_ids = request.data.get("task_ids") or []
        if not task_ids:
            return Response({"detail": "Veuillez fournir au moins une tâche."}, status=status.HTTP_400_BAD_REQUEST)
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
            return Response({"detail": "Tâche introuvable."}, status=status.HTTP_404_NOT_FOUND)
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
        if (
            request.user.role == User.Role.OPERATOR
            and cc.created_by_id != request.user.id
            and not request.user.is_superuser
        ):
            return Response(
                {"detail": "Vous ne pouvez annuler que vos propres Change Controls."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            cc = cancel_change_control(cc, request.user)
        except ChangeControlError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ChangeControlDetailSerializer(cc, context={"request": request}).data)
