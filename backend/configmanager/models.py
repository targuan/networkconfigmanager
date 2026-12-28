from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        OPERATOR = "operator", "Opérateur"
        APPROVER = "approver", "Approbateur"
        ADMIN = "admin", "Administrateur"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.OPERATOR,
    )

    @property
    def can_edit_config(self) -> bool:
        return self.role in (self.Role.OPERATOR, self.Role.ADMIN)

    @property
    def can_approve_cc(self) -> bool:
        return self.role in (self.Role.APPROVER, self.Role.ADMIN)

    def __str__(self) -> str:
        return f"{self.username} ({self.get_role_display()})"


class PlatformChoices(models.TextChoices):
    EOS = "eos", "Arista EOS"
    IOS = "ios", "Cisco IOS"
    IOSXE = "iosxe", "Cisco IOS XE"


class Configlet(models.Model):
    class TargetPlatform(models.TextChoices):
        EOS = "eos", "Arista EOS"
        IOS = "ios", "Cisco IOS"
        IOSXE = "iosxe", "Cisco IOS XE"
        ANY = "any", "Multi-plateforme"

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True, default="")
    platform = models.CharField(
        max_length=16,
        choices=TargetPlatform.choices,
        default=TargetPlatform.ANY,
    )
    content = models.TextField(blank=True, default="")
    version = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_configlets",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_configlets",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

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
        SIMULATED = "simulated", "Simulé"
        REAL = "real", "Réel"

    class Transport(models.TextChoices):
        SIMULATED = "simulated", "Simulateur intégré"
        SSH_NETMIKO = "ssh_netmiko", "SSH (Netmiko)"
        EAPI = "eapi", "Arista eAPI (JSON-RPC)"

    class SyncStatus(models.TextChoices):
        IN_SYNC = "in_sync", "Conforme"
        OUT_OF_SYNC = "out_of_sync", "Dérive détectée"
        UNREACHABLE = "unreachable", "Injoignable"
        UNASSIGNED = "unassigned", "Sans configlet"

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

    # One primary configlet per device (simplified CloudVision model)
    configlet = models.ForeignKey(
        Configlet,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="devices",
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
        SYNC = "sync", "Synchronisation"
        DRIFT_DETECTION = "drift_detection", "Détection de dérive"
        MANUAL = "manual", "Manuel"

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
        DRAFT = "draft", "Brouillon"
        PENDING_APPROVAL = "pending_approval", "En attente d'approbation"
        APPROVED = "approved", "Approuvé"
        REJECTED = "rejected", "Rejeté"
        EXECUTING = "executing", "En cours d'exécution"
        COMPLETED = "completed", "Exécuté"
        COMPLETED_WITH_ERRORS = "completed_with_errors", "Exécuté avec erreurs"
        CANCELLED = "cancelled", "Annulé"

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
        APPLY_CONFIGLET = "apply_configlet", "Appliquer le configlet"
        REMOVE_CONFIGLET = "remove_configlet", "Retirer le configlet"
        ROLLBACK = "rollback", "Rollback de configuration"

    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        IN_CHANGE_CONTROL = "in_change_control", "Dans un Change Control"
        APPROVED = "approved", "Approuvée"
        RUNNING = "running", "En cours"
        COMPLETED = "completed", "Terminée"
        FAILED = "failed", "Échouée"
        CANCELLED = "cancelled", "Annulée"
        SUPERSEDED = "superseded", "Remplacée"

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
