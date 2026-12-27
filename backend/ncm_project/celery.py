import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ncm_project.settings")

app = Celery("ncm_project")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
