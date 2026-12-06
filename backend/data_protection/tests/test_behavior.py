"""Phase 9: behaviour indicators and the per-user anomaly score."""
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from activity.models import ActivityLog
from data_protection.behavior import analyse, indicators
from data_protection.engine import evaluate_abnormal_activity
from data_protection.models import SecurityEvent


def log(user, action="PREDICTION", when=None, ip="10.0.0.1"):
    return ActivityLog(user=user, action=action, description=action, ip_address=ip, timestamp=when or timezone.now())


@pytest.mark.django_db
def test_indicators_count_by_action(user):
    ActivityLog.objects.bulk_create([log(user, "LOGIN"), log(user, "LOGIN_FAILED"), log(user, "FILE_DOWNLOAD"),
                                     log(user, "FILE_DOWNLOAD", ip="10.0.0.2"), log(user, "DATA_EXPORT")])
    ind = indicators(user, 24)
    assert (ind["logins"], ind["failed_logins"], ind["downloads"], ind["exports"]) == (1, 1, 2, 1)
    assert ind["distinct_ips"] == 2 and ind["total_requests"] == 5


@pytest.mark.django_db
def test_old_activity_is_outside_the_window(user):
    ActivityLog.objects.bulk_create([log(user, "LOGIN", when=timezone.now() - timedelta(days=3))])
    assert indicators(user, 24)["logins"] == 0


@pytest.mark.django_db
def test_no_score_without_enough_history(user):
    ActivityLog.objects.bulk_create([log(user) for _ in range(50)])
    assert analyse(user).anomaly_score is None


def _history(user, days=10, every_hours=6):
    now = timezone.now()
    return [log(user, when=now - timedelta(hours=h)) for h in range(2, days * 24, every_hours)]


@pytest.mark.django_db
def test_normal_hour_scores_low(user):
    ActivityLog.objects.bulk_create(_history(user) + [log(user)])
    profile = analyse(user)
    assert profile.baseline is not None and profile.anomaly_score is not None and profile.anomaly_score < 3


@pytest.mark.django_db
def test_burst_scores_high_and_raises_abnormal_activity(user):
    ActivityLog.objects.bulk_create(_history(user) + [log(user) for _ in range(40)])
    profile = analyse(user)
    assert profile.anomaly_score >= 3
    assert any("standard deviations" in f for f in profile.flags)
    d = evaluate_abnormal_activity(user)
    assert d.triggered and d.event.event_type == "ABNORMAL_ACTIVITY"


@pytest.mark.django_db
def test_behavior_command_runs(user):
    ActivityLog.objects.bulk_create(_history(user) + [log(user) for _ in range(40)])
    call_command("run_behavior_analysis", verbosity=0)
    assert SecurityEvent.objects.filter(event_type="ABNORMAL_ACTIVITY", user=user).count() == 1
