"""
Data retention: delete activity-log entries older than each organisation's `log_retention_days`
(default 365). Run daily from cron / Task Scheduler / a Render cron job:

    python manage.py apply_retention            # delete
    python manage.py apply_retention --dry-run  # only report what would be deleted

Rows of accounts with no organisation use --default-days. Security events and alerts are kept:
they are the incident record and are small.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from activity.models import ActivityLog
from organizations.models import Organization


class Command(BaseCommand):
    help = "Delete activity logs older than each organisation's retention period."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--default-days", type=int, default=365)

    def handle(self, *args, **opts):
        now = timezone.now()
        total = 0
        scopes = [(org.name, {"organization": org}, org.log_retention_days) for org in Organization.objects.all()]
        scopes.append(("(no organisation)", {"organization__isnull": True}, opts["default_days"]))
        for name, scope, days in scopes:
            old = ActivityLog.objects.filter(timestamp__lt=now - timedelta(days=days), **scope)
            n = old.count()
            if n and not opts["dry_run"]:
                old.delete()  # queryset delete: the model's append-only guard applies to single rows only
            total += n
            if n:
                self.stdout.write(f"{name}: {n} log entries older than {days} days {'would be ' if opts['dry_run'] else ''}deleted")
        self.stdout.write(self.style.SUCCESS(f"Done. {total} entries {'to delete' if opts['dry_run'] else 'deleted'}."))
