from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from configmanager.services import search_service


class Command(BaseCommand):
    help = "Rebuild all Elasticsearch search indices from the database."

    def handle(self, *args, **options):
        if not settings.ELASTICSEARCH_URL:
            raise CommandError("ELASTICSEARCH_URL is not configured. Set it to your Elasticsearch URL.")
        try:
            counts = search_service.rebuild_all()
        except Exception as exc:
            raise CommandError(f"Failed to rebuild search indices: {exc}") from exc
        for search_type, count in counts.items():
            self.stdout.write(f"  {search_type}: {count} document(s) indexed")
        self.stdout.write(self.style.SUCCESS("Search indices rebuilt successfully."))
