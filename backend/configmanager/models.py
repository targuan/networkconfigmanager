from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.Model):
    class Name(models.TextChoices):
        OPERATOR = "operator", "Operator"
        APPROVER = "approver", "Approver"
        ADMIN = "admin", "Administrator"

    name = models.CharField(max_length=20, choices=Name.choices, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.get_name_display()


class User(AbstractUser):
    roles = models.ManyToManyField(Role, related_name="users", blank=True)

    def has_role(self, *names: str) -> bool:
        """Check combined roles: superusers always pass, otherwise at least
        one of the given roles must be assigned."""
        if self.is_superuser:
            return True
        return self.roles.filter(name__in=names).exists()

    @property
    def can_edit_config(self) -> bool:
        return self.has_role(Role.Name.OPERATOR, Role.Name.ADMIN)

    @property
    def can_approve_cc(self) -> bool:
        return self.has_role(Role.Name.APPROVER, Role.Name.ADMIN)

    @property
    def is_admin(self) -> bool:
        return self.has_role(Role.Name.ADMIN)

    @property
    def role_display(self) -> str:
        return ", ".join(role.get_name_display() for role in self.roles.all()) or "—"

    def __str__(self) -> str:
        return f"{self.username} ({self.role_display})"


class PlatformChoices(models.TextChoices):
    EOS = "eos", "Arista EOS"
    IOS = "ios", "Cisco IOS"
    IOSXE = "iosxe", "Cisco IOS XE"


class ConfigurationRevision(models.Model):
    """A versioned configuration revision owned by a device.

    The revision promoted as intended configuration triggers the push task
    on its device (see task_service).
    """

    device = models.ForeignKey(
        "Device",
        on_delete=models.CASCADE,
        related_name="revisions",
    )
    version = models.PositiveIntegerField()
    content = models.TextField()
    comment = models.CharField(max_length=255, blank=True, default="")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        unique_together = ("device", "version")

    def __str__(self) -> str:
        return f"{self.device.hostname} v{self.version}"


class Device(models.Model):
    class ConnectionMode(models.TextChoices):
        SIMULATED = "simulated", "Simulated"
        REAL = "real", "Real"

    class Transport(models.TextChoices):
        SIMULATED = "simulated", "Integrated simulator"
        SSH_NETMIKO = "ssh_netmiko", "SSH (Netmiko)"
        EAPI = "eapi", "Arista eAPI (JSON-RPC)"
        NAPALM = "napalm", "Napalm (EOS)"

    class SyncStatus(models.TextChoices):
        IN_SYNC = "in_sync", "Compliant"
        OUT_OF_SYNC = "out_of_sync", "Drift detected"
        UNREACHABLE = "unreachable", "Unreachable"
        UNASSIGNED = "unassigned", "No intended revision"

    hostname = models.CharField(max_length=120, unique=True)
    management_ip = models.CharField(max_length=64)
    platform = models.CharField(
        max_length=16,
        choices=PlatformChoices.choices,
        default=PlatformChoices.EOS,
    )
    model = models.CharField(max_length=120, blank=True, default="")
    os_version = models.CharField(max_length=64, blank=True, default="")
    boot_image = models.CharField(max_length=255, blank=True, default="")
    reboot_pending_until = models.DateTimeField(null=True, blank=True)
    site = models.CharField(max_length=120, blank=True, default="")
    connection_mode = models.CharField(
        max_length=16,
        choices=ConnectionMode.choices,
        default=ConnectionMode.SIMULATED,
    )
    transport = models.CharField(
        max_length=20,
        choices=Transport.choices,
        default=Transport.SIMULATED,
    )
    ssh_port = models.PositiveIntegerField(default=22)
    api_port = models.PositiveIntegerField(default=443)
    username = models.CharField(max_length=120, blank=True, default="")
    password = models.CharField(max_length=255, blank=True, default="")
    enable_secret = models.CharField(max_length=255, blank=True, default="")
    verify_ssl = models.BooleanField(default=False)

    # The revision promoted as the intended configuration of this device.
    intended_revision = models.ForeignKey(
        "ConfigurationRevision",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="intended_for_devices",
    )
    running_config = models.TextField(blank=True, default="")
    intended_config = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=SyncStatus.choices,
        default=SyncStatus.UNASSIGNED,
    )
    last_sync_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["hostname"]

    @property
    def vendor(self) -> str:
        if self.platform == PlatformChoices.EOS:
            return "Arista"
        return "Cisco"

    def __str__(self) -> str:
        return f"{self.hostname} ({self.get_platform_display()})"


class RunningConfigSnapshot(models.Model):
    class Source(models.TextChoices):
        SYNC = "sync", "Synchronization"
        DRIFT_DETECTION = "drift_detection", "Drift detection"
        MANUAL = "manual", "Manual"

    device = models.ForeignKey(
        Device,
        on_delete=models.CASCADE,
        related_name="config_snapshots",
    )
    content = models.TextField()
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.SYNC)
    captured_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-captured_at"]

    def __str__(self) -> str:
        return f"{self.device.hostname} @ {self.captured_at.isoformat()}"


class ConfigurationRevisionDiff(models.Model):
    """Persisted full-configuration diff generated for a device revision."""

    revision = models.OneToOneField(
        ConfigurationRevision,
        on_delete=models.CASCADE,
        related_name="stored_diff",
    )
    snapshot = models.ForeignKey(
        RunningConfigSnapshot,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revision_diffs",
    )
    base_config = models.TextField(blank=True, default="")
    diff_unified = models.TextField(blank=True, default="")
    diff_stats = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"Diff for {self.revision}"


class ChangeControl(models.Model):
    class ExecutionMode(models.TextChoices):
        SEQUENTIAL = "sequential", "Sequential"
        PARALLEL = "parallel", "Parallel"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_APPROVAL = "pending_approval", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        EXECUTING = "executing", "Executing"
        COMPLETED = "completed", "Executed"
        COMPLETED_WITH_ERRORS = "completed_with_errors", "Executed with errors"
        CANCELLED = "cancelled", "Cancelled"

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    execution_mode = models.CharField(
        max_length=20,
        choices=ExecutionMode.choices,
        default=ExecutionMode.SEQUENTIAL,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_change_controls",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="submitted_change_controls",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_change_controls",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(blank=True, default="")
    executed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="executed_change_controls",
    )
    executed_at = models.DateTimeField(null=True, blank=True)
    celery_task_id = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def ordered_tasks(self):
        return self.tasks.select_related("device", "revision").order_by("change_control_position", "id")

    def __str__(self) -> str:
        return f"CC-{self.id}: {self.title} [{self.get_status_display()}]"


class ChangeControlEvent(models.Model):
    change_control = models.ForeignKey(
        ChangeControl,
        on_delete=models.CASCADE,
        related_name="events",
    )
    event_type = models.CharField(max_length=40)
    message = models.TextField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class Task(models.Model):
    class Kind(models.TextChoices):
        CONFIGURATION = "configuration", "Configuration"
        OS_UPGRADE = "os_upgrade", "OS upgrade"
        CUSTOM = "custom", "Custom"

    class Action(models.TextChoices):
        APPLY_CONFIGLET = "apply_configlet", "Apply configuration"
        REMOVE_CONFIGLET = "remove_configlet", "Remove configuration"
        ROLLBACK = "rollback", "Configuration rollback"
        OS_UPGRADE = "os_upgrade", "OS upgrade"
        CUSTOM = "custom", "Custom"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_CHANGE_CONTROL = "in_change_control", "In a Change Control"
        APPROVED = "approved", "Approved"
        RUNNING = "running", "Running"
        WAITING = "waiting", "Waiting"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        SUPERSEDED = "superseded", "Superseded"

    device = models.ForeignKey(
        Device,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    revision = models.ForeignKey(
        ConfigurationRevision,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    revision_version = models.PositiveIntegerField(null=True, blank=True)
    action = models.CharField(
        max_length=24,
        choices=Action.choices,
        default=Action.APPLY_CONFIGLET,
    )
    kind = models.CharField(
        max_length=24,
        choices=Kind.choices,
        default=Kind.CONFIGURATION,
    )
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING,
    )
    description = models.CharField(max_length=255, blank=True, default="")

    previous_config = models.TextField(blank=True, default="")
    proposed_config = models.TextField(blank=True, default="")
    diff_unified = models.TextField(blank=True, default="")
    diff_stats = models.JSONField(default=dict, blank=True)
    approved_running_config_hash = models.CharField(max_length=64, blank=True, default="")

    execution_log = models.TextField(blank=True, default="")
    error_message = models.TextField(blank=True, default="")

    change_control = models.ForeignKey(
        ChangeControl,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    change_control_position = models.PositiveIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_tasks",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    executed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Task-{self.id} {self.device.hostname} [{self.get_status_display()}]"


class TaskStep(models.Model):
    class Kind(models.TextChoices):
        ACTION = "action", "Action"
        WAIT = "wait", "Wait"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        WAITING = "waiting", "Waiting"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        SKIPPED = "skipped", "Skipped"

    class WaitCondition(models.TextChoices):
        TIME = "time", "Fixed delay"
        DEVICE_REACHABLE = "device_reachable", "Device reachable"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="steps")
    position = models.PositiveIntegerField()
    kind = models.CharField(max_length=16, choices=Kind.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    handler = models.CharField(max_length=120, blank=True, default="")
    payload = models.JSONField(default=dict, blank=True)
    wait_condition = models.CharField(
        max_length=32,
        choices=WaitCondition.choices,
        blank=True,
        default="",
    )
    wait_seconds = models.PositiveIntegerField(null=True, blank=True)
    probe_interval_seconds = models.PositiveIntegerField(default=5)
    max_wait_seconds = models.PositiveIntegerField(default=300)
    max_attempts = models.PositiveIntegerField(default=1)
    attempts = models.PositiveIntegerField(default=0)
    resume_at = models.DateTimeField(null=True, blank=True)
    execution_lease_until = models.DateTimeField(null=True, blank=True)
    celery_task_id = models.CharField(max_length=255, blank=True, default="")
    last_error = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["task", "position"], name="unique_task_step_position")]

    def __str__(self) -> str:
        return f"Task-{self.task_id} step-{self.position} [{self.get_status_display()}]"
