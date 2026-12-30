from django.core.management.base import BaseCommand

from configmanager.services.change_control_service import recover_stale_executions


class Command(BaseCommand):
    help = "Fail Change Control executions that have exceeded the stale execution timeout."

    def handle(self, *args, **options):
        result = recover_stale_executions()
        self.stdout.write(f"Recovered {result['recovered']} stale Change Control execution(s).")
