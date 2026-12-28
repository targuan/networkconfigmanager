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


class Configlet(models.Model):
    class TargetPlatform(models.TextChoices):
        EOS = "eos", "Arista EOS"
        IOS = "ios", "Cisco IOS"
        IOSXE = "iosxe", "Cisco IOS XE"
        ANY = "any", "Multi-platform"

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True, default="")
    platform = models.CharField(
        max_length=16,
        choices=TargetPlatform.choices,
        default=TargetPlatform.ANY,
    )
    # The revision promoted as intended configuration. Promoting a revision
    # triggers the push task on the associated device (see task_service).
    intended_revision = models.ForeignKey(
        "ConfigletRevision",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="intended_for_configlets",
    )

    class Meta:
        ordering = ["name"]

    @property
    def first_revision(self) -> "ConfigletRevision | None":
        return self.revisions.order_by("version").first()

    @property
    def latest_revision(self) -> "ConfigletRevision | None":
        return self.revisions.order_by("-version").first()

    @property
    def content(self) -> str:
        revision = self.latest_revision
        return revision.content if revision else ""

    @property
    def version(self) -> int:
        revision = self.latest_revision
        return revision.version if revision else 0

    @property
    def intended_content(self) -> str:
        revision = self.intended_revision
        return revision.content if revision else ""

    @property
    def intended_version(self) -> int:
        revision = self.intended_revision
        return revision.version if revision else 0

    @property
    def created_by(self):
        revision = self.first_revision
        return revision.author if revision else None

    @property
    def updated_by(self):
        revision = self.latest_revision
        return revision.author if revision else None

    @property
    def created_at(self):
        revision = self.first_revision
        return revision.created_at if revision else None

    @property
    def updated_at(self):
        revision = self.latest_revision
        return revision.created_at if revision else None

    def __str__(self) -> str:
        return f"{self.name} (v{self.version})"


class ConfigletRevision(models.Model):
    configlet = models.ForeignKey(
        Configlet,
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
        unique_together = ("configlet", "version")

    def __str__(self) -> str:
        return f"{self.configlet.name} v{self.version}"


class Device(models.Model):
    class ConnectionMode(models.TextChoices):
        SIMULATED = "simulated", "Simulated"
        REAL = "real", "Real"

    class Transport(models.TextChoices):
        SIMULATED = "simulated", "Integrated simulator"
        SSH_NETMIKO = "ssh_netmiko", "SSH (Netmiko)"
        EAPI = "eapi", "Arista eAPI (JSON-RPC)"

    class SyncStatus(models.TextChoices):
        IN_SYNC = "in_sync", "Compliant"
        OUT_OF_SYNC = "out_of_sync", "Drift detected"
        UNREACHABLE = "unreachable", "Unreachable"
        UNASSIGNED = "unassigned", "No configlet"

    hostname = models.CharField(max_length=120, unique=True)
    management_ip = models.CharField(max_length=64)
    platform = models.CharField(
        max_length=16,
        choices=PlatformChoices.choices,
        default=PlatformChoices.EOS,
    )
    model = models.CharField(max_length=120, blank=True, default="")
    os_version = models.CharField(max_length=64, blank=True, default="")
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

    # One-to-one: a device has at most one configlet, a configlet is linked to at most one device.
    configlet = models.OneToOneField(
        Configlet,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="device",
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


class ChangeControl(models.Model):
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
    class Action(models.TextChoices):
        APPLY_CONFIGLET = "apply_configlet", "Apply configlet"
        REMOVE_CONFIGLET = "remove_configlet", "Remove configlet"
        ROLLBACK = "rollback", "Configuration rollback"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_CHANGE_CONTROL = "in_change_control", "In a Change Control"
        APPROVED = "approved", "Approved"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        SUPERSEDED = "superseded", "Superseded"

    device = models.ForeignKey(
        Device,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    configlet = models.ForeignKey(
        Configlet,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    configlet_revision = models.ForeignKey(
        ConfigletRevision,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    configlet_name = models.CharField(max_length=120, blank=True, default="")
    configlet_version = models.PositiveIntegerField(null=True, blank=True)
    action = models.CharField(
        max_length=24,
        choices=Action.choices,
        default=Action.APPLY_CONFIGLET,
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

    execution_log = models.TextField(blank=True, default="")
    error_message = models.TextField(blank=True, default="")

    change_control = models.ForeignKey(
        ChangeControl,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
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
