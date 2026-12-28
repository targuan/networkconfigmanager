from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import (
    ChangeControl,
    ChangeControlEvent,
    Configlet,
    ConfigletRevision,
    Device,
    Role,
    Task,
    User,
)
from .services.diff_engine import compute_side_by_side


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=6)
    roles = serializers.SlugRelatedField(many=True, slug_field="name", queryset=Role.objects.all())
    role_display = serializers.CharField(read_only=True)
    can_edit_config = serializers.BooleanField(read_only=True)
    can_approve_cc = serializers.BooleanField(read_only=True)
    is_admin = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "roles",
            "role_display",
            "can_edit_config",
            "can_approve_cc",
            "is_admin",
            "is_active",
            "date_joined",
            "password",
        ]
        read_only_fields = ["id", "date_joined", "role_display", "can_edit_config", "can_approve_cc", "is_admin"]
        extra_kwargs = {"username": {"required": True}}

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        roles = validated_data.pop("roles", [])
        user = User(**validated_data)
        if password:
            user.set_password(password)
        user.save()
        user.roles.set(roles)
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        roles = validated_data.pop("roles", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        if roles is not None:
            instance.roles.set(roles)
        return instance


class RoleSerializer(serializers.ModelSerializer):
    name_display = serializers.CharField(source="get_name_display", read_only=True)

    class Meta:
        model = Role
        fields = ["id", "name", "name_display"]


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class ConfigletRevisionSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(source="author.username", read_only=True, default="")
    is_intended = serializers.SerializerMethodField()

    class Meta:
        model = ConfigletRevision
        fields = ["id", "version", "content", "comment", "author_username", "created_at", "is_intended"]

    def get_is_intended(self, obj):
        return obj.configlet.intended_revision_id == obj.id


class ConfigletSerializer(serializers.ModelSerializer):
    platform_display = serializers.CharField(source="get_platform_display", read_only=True)
    content = serializers.CharField(required=False, allow_blank=True)
    device_count = serializers.SerializerMethodField()
    assigned_devices = serializers.SerializerMethodField()
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default="")
    updated_by_username = serializers.CharField(source="updated_by.username", read_only=True, default="")
    comment = serializers.CharField(write_only=True, required=False, allow_blank=True, default="")

    class Meta:
        model = Configlet
        fields = [
            "id",
            "name",
            "description",
            "platform",
            "platform_display",
            "content",
            "version",
            "device_count",
            "assigned_devices",
            "created_by_username",
            "updated_by_username",
            "created_at",
            "updated_at",
            "comment",
            "intended_revision",
            "intended_version",
            "intended_content",
        ]
        read_only_fields = [
            "id",
            "version",
            "device_count",
            "assigned_devices",
            "created_by_username",
            "updated_by_username",
            "created_at",
            "updated_at",
            "intended_revision",
            "intended_version",
            "intended_content",
        ]

    def get_device_count(self, obj):
        return Device.objects.filter(configlet=obj).count()

    def get_assigned_devices(self, obj):
        return [
            {"id": d.id, "hostname": d.hostname, "platform": d.platform, "status": d.status}
            for d in Device.objects.filter(configlet=obj).order_by("hostname")
        ]


class DeviceSerializer(serializers.ModelSerializer):
    platform_display = serializers.CharField(source="get_platform_display", read_only=True)
    connection_mode_display = serializers.CharField(source="get_connection_mode_display", read_only=True)
    transport_display = serializers.CharField(source="get_transport_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    vendor = serializers.CharField(read_only=True)
    configlet_name = serializers.CharField(source="configlet.name", read_only=True, default=None)
    configlet_version = serializers.IntegerField(source="configlet.intended_version", read_only=True, default=None)
    has_credentials = serializers.SerializerMethodField()
    pending_tasks_count = serializers.SerializerMethodField()
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    enable_secret = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = Device
        fields = [
            "id",
            "hostname",
            "management_ip",
            "platform",
            "platform_display",
            "vendor",
            "model",
            "os_version",
            "site",
            "connection_mode",
            "connection_mode_display",
            "transport",
            "transport_display",
            "ssh_port",
            "api_port",
            "username",
            "password",
            "enable_secret",
            "has_credentials",
            "verify_ssl",
            "configlet",
            "configlet_name",
            "configlet_version",
            "running_config",
            "intended_config",
            "status",
            "status_display",
            "pending_tasks_count",
            "last_sync_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "platform_display",
            "connection_mode_display",
            "transport_display",
            "status_display",
            "vendor",
            "configlet_name",
            "configlet_version",
            "has_credentials",
            "intended_config",
            "status",
            "pending_tasks_count",
            "last_sync_at",
            "created_at",
            "updated_at",
        ]

    def get_has_credentials(self, obj) -> bool:
        return bool(obj.username and obj.password)

    def get_pending_tasks_count(self, obj) -> int:
        return obj.tasks.filter(
            status__in=[Task.Status.PENDING, Task.Status.IN_CHANGE_CONTROL, Task.Status.APPROVED]
        ).count()

    def update(self, instance, validated_data):
        # Preserve existing secrets if omitted or sent empty on update
        if "password" in validated_data and validated_data["password"] == "":
            validated_data.pop("password")
        if "enable_secret" in validated_data and validated_data["enable_secret"] == "":
            validated_data.pop("enable_secret")
        return super().update(instance, validated_data)


class DeviceDiffSerializer(serializers.Serializer):
    device_id = serializers.IntegerField()
    hostname = serializers.CharField()
    diff_unified = serializers.CharField()
    diff_stats = serializers.DictField()
    diff_rows = serializers.ListField()


class TaskListSerializer(serializers.ModelSerializer):
    device_hostname = serializers.CharField(source="device.hostname", read_only=True)
    device_platform = serializers.CharField(source="device.platform", read_only=True)
    device_platform_display = serializers.CharField(source="device.get_platform_display", read_only=True)
    device_connection_mode = serializers.CharField(source="device.connection_mode", read_only=True)
    action_display = serializers.CharField(source="get_action_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    change_control_title = serializers.CharField(source="change_control.title", read_only=True, default=None)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default="")

    class Meta:
        model = Task
        fields = [
            "id",
            "device",
            "device_hostname",
            "device_platform",
            "device_platform_display",
            "device_connection_mode",
            "configlet",
            "configlet_name",
            "configlet_version",
            "action",
            "action_display",
            "status",
            "status_display",
            "description",
            "diff_stats",
            "change_control",
            "change_control_title",
            "created_by_username",
            "created_at",
            "updated_at",
            "executed_at",
        ]


class TaskDetailSerializer(TaskListSerializer):
    diff_rows = serializers.SerializerMethodField()

    class Meta(TaskListSerializer.Meta):
        fields = TaskListSerializer.Meta.fields + [
            "previous_config",
            "proposed_config",
            "diff_unified",
            "diff_rows",
            "execution_log",
            "error_message",
        ]

    def get_diff_rows(self, obj):
        return compute_side_by_side(obj.previous_config, obj.proposed_config)


class ChangeControlEventSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, default="system")

    class Meta:
        model = ChangeControlEvent
        fields = ["id", "event_type", "message", "actor_username", "created_at"]


class ChangeControlListSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default="")
    submitted_by_username = serializers.CharField(source="submitted_by.username", read_only=True, default="")
    reviewed_by_username = serializers.CharField(source="reviewed_by.username", read_only=True, default="")
    executed_by_username = serializers.CharField(source="executed_by.username", read_only=True, default="")
    task_count = serializers.IntegerField(source="tasks.count", read_only=True)
    devices_summary = serializers.SerializerMethodField()

    class Meta:
        model = ChangeControl
        fields = [
            "id",
            "title",
            "description",
            "status",
            "status_display",
            "task_count",
            "devices_summary",
            "created_by",
            "created_by_username",
            "submitted_by_username",
            "submitted_at",
            "reviewed_by_username",
            "reviewed_at",
            "review_comment",
            "executed_by_username",
            "executed_at",
            "celery_task_id",
            "created_at",
            "updated_at",
        ]

    def get_devices_summary(self, obj):
        return list(obj.tasks.values_list("device__hostname", flat=True).distinct())


class ChangeControlDetailSerializer(ChangeControlListSerializer):
    tasks = TaskDetailSerializer(many=True, read_only=True)
    events = ChangeControlEventSerializer(many=True, read_only=True)
    can_approve = serializers.SerializerMethodField()

    class Meta(ChangeControlListSerializer.Meta):
        fields = ChangeControlListSerializer.Meta.fields + ["tasks", "events", "can_approve"]

    def get_can_approve(self, obj) -> bool:
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        user = request.user
        if obj.status != ChangeControl.Status.PENDING_APPROVAL:
            return False
        if not user.can_approve_cc:
            return False
        from django.conf import settings

        is_own = obj.created_by_id == user.id or obj.submitted_by_id == user.id
        if is_own and not (user.is_admin and settings.ALLOW_ADMIN_SELF_APPROVAL):
            return False
        return True
