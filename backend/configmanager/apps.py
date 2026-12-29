from django.apps import AppConfig


class ConfigmanagerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "configmanager"
    verbose_name = "Network Config Manager"

    def ready(self):
        # Register custom Prometheus metrics at startup.
        from . import metrics  # noqa: F401
        from . import search_signals  # noqa: F401
