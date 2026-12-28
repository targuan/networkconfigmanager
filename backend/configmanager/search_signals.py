import logging

from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import ChangeControl, Configlet, ConfigletRevision, Device, Task
from .services import search_service

logger = logging.getLogger(__name__)


@receiver(post_save, sender=Device)
def device_saved(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.index_device(instance.pk))


@receiver(post_delete, sender=Device)
def device_deleted(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.delete_document("devices", instance.pk))


@receiver(post_save, sender=Configlet)
def configlet_saved(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.index_configlet(instance.pk))


@receiver(post_delete, sender=Configlet)
def configlet_deleted(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.delete_document("configlets", instance.pk))


@receiver(post_save, sender=ConfigletRevision)
def configlet_revision_saved(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.index_configlet(instance.configlet_id))


@receiver(post_save, sender=Task)
def task_saved(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.index_task(instance.pk))


@receiver(post_delete, sender=Task)
def task_deleted(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.delete_document("tasks", instance.pk))


@receiver(post_save, sender=ChangeControl)
def change_control_saved(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.index_change_control(instance.pk))


@receiver(post_delete, sender=ChangeControl)
def change_control_deleted(sender, instance, **kwargs):
    transaction.on_commit(lambda: search_service.delete_document("changeControls", instance.pk))
