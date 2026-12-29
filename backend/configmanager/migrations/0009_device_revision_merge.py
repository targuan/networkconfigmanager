import django.db.models.deletion
from django.db import migrations, models


def merge_configlets_into_devices(apps, schema_editor):
    Configlet = apps.get_model("configmanager", "Configlet")
    Device = apps.get_model("configmanager", "Device")
    Task = apps.get_model("configmanager", "Task")

    for device in Device.objects.exclude(configlet=None).select_related("configlet"):
        configlet = device.configlet
        revisions = list(configlet.revisions.order_by("version"))
        for index, revision in enumerate(revisions, start=1):
            revision.device = device
            revision.version = index
            revision.save(update_fields=["device", "version"])
        revision_ids = {revision.id for revision in revisions}
        intended = configlet.intended_revision
        device.intended_revision = intended if intended and intended.id in revision_ids else None
        device.intended_config = device.intended_revision.content if device.intended_revision else ""
        device.save(update_fields=["intended_revision", "intended_config", "updated_at"])

    # Keep denormalized task version labels in sync with renumbered revisions.
    for task in Task.objects.exclude(revision=None).select_related("revision"):
        if task.revision_version != task.revision.version:
            task.revision_version = task.revision.version
            task.save(update_fields=["revision_version"])

    # Orphan configlets (not linked to any device) and their revisions are deleted.
    Configlet.objects.filter(device__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("configmanager", "0008_configlet_intended_revision_task_configlet_revision"),
    ]

    operations = [
        migrations.RenameModel(
            old_name="ConfigletRevision",
            new_name="DeviceRevision",
        ),
        migrations.RenameField(
            model_name="task",
            old_name="configlet_revision",
            new_name="revision",
        ),
        migrations.RenameField(
            model_name="task",
            old_name="configlet_version",
            new_name="revision_version",
        ),
        migrations.AddField(
            model_name="device",
            name="intended_revision",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="intended_for_devices",
                to="configmanager.devicerevision",
            ),
        ),
        migrations.AddField(
            model_name="devicerevision",
            name="device",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="revisions",
                to="configmanager.device",
            ),
        ),
        migrations.RunPython(merge_configlets_into_devices, migrations.RunPython.noop),
        migrations.AlterUniqueTogether(
            name="devicerevision",
            unique_together=set(),
        ),
        migrations.RemoveField(
            model_name="devicerevision",
            name="configlet",
        ),
        migrations.RemoveField(
            model_name="device",
            name="configlet",
        ),
        migrations.DeleteModel(
            name="Configlet",
        ),
        migrations.RemoveField(
            model_name="task",
            name="configlet",
        ),
        migrations.RemoveField(
            model_name="task",
            name="configlet_name",
        ),
        migrations.AlterField(
            model_name="devicerevision",
            name="device",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="revisions",
                to="configmanager.device",
            ),
        ),
        migrations.AlterUniqueTogether(
            name="devicerevision",
            unique_together={("device", "version")},
        ),
    ]
