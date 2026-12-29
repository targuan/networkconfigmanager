from django.db import migrations


def seed_roles(apps, schema_editor):
    Role = apps.get_model("configmanager", "Role")
    for name in ("operator", "approver", "admin"):
        Role.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("configmanager", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_roles, migrations.RunPython.noop),
    ]
