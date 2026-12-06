"""
Evaluate the ABNORMAL_ACTIVITY rule for every active user. Schedule it hourly:
  Linux cron:           0 * * * * cd /path/backend && .venv/bin/python manage.py run_behavior_analysis
  Windows Task Scheduler: run  python manage.py run_behavior_analysis  every hour
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from data_protection.engine import evaluate_abnormal_activity


class Command(BaseCommand):
    help = "Run behaviour analysis and raise ABNORMAL_ACTIVITY events for unusual users."

    def handle(self, *args, **options):
        since = timezone.now() - timedelta(hours=1)
        users = get_user_model().objects.filter(is_active=True, activity_logs__timestamp__gte=since).distinct()
        checked = flagged = 0
        for user in users:
            checked += 1
            if evaluate_abnormal_activity(user).new_event:
                flagged += 1
                self.stdout.write(self.style.WARNING(f"Abnormal activity: {user.username}"))
        self.stdout.write(self.style.SUCCESS(f"Checked {checked} active user(s); {flagged} new event(s)."))
