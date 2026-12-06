"""
Dashboard aggregations. Admins get system-wide figures; users get their own (Decision D9).
Every number is one aggregate query; daily series are zero-filled so charts have no gaps.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from activity.models import ActivityLog
from alerts.models import Alert
from common.choices import ActivitySeverity, AlertStatus, Severity
from common.permissions import is_admin
from common.tenancy import tenant_filter
from data_protection.models import SecurityEvent
from files.models import ProtectedFile
from predictions.models import Prediction

SUSPICIOUS = [ActivitySeverity.HIGH, ActivitySeverity.CRITICAL]


def _scoped(user, qs, field="user"):
    """Admins: their whole organisation. Users: their own rows."""
    return tenant_filter(qs, user) if is_admin(user) else qs.filter(**{field: user})


def summary(user) -> dict:
    admin = is_admin(user)
    since_30d = timezone.now() - timedelta(days=30)
    data = {
        "scope": "system" if admin else "personal",
        "total_users": None,
        "active_users": None,
        "total_predictions": _scoped(user, Prediction.objects.all()).count(),
        "open_alerts": _scoped(user, Alert.objects.filter(status__in=[AlertStatus.NEW, AlertStatus.ACKNOWLEDGED])).count(),
        "suspicious_activities": _scoped(user, ActivityLog.objects.filter(severity__in=SUSPICIOUS, timestamp__gte=since_30d)).count(),
        "protected_files": _scoped(user, ProtectedFile.objects.all(), "owner").count(),
    }
    if admin:
        User = get_user_model()
        members = tenant_filter(User.objects.all(), user)
        data["total_users"] = members.count()
        data["active_users"] = (members.filter(activity_logs__timestamp__gte=timezone.now() - timedelta(hours=24))
                                .distinct().count())
    return data


def _daily(qs, field: str, start: date, end: date) -> list[dict]:
    counts = {row["day"]: row["count"] for row in
              qs.annotate(day=TruncDate(field)).values("day").annotate(count=Count("id")).order_by()}
    days = (end - start).days + 1
    return [{"date": (start + timedelta(days=i)).isoformat(), "count": counts.get(start + timedelta(days=i), 0)}
            for i in range(days)]


def charts(user, days: int) -> dict:
    days = max(1, min(days, 365))
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    since = timezone.make_aware(datetime.combine(start, time.min))

    predictions = _scoped(user, Prediction.objects.filter(created_at__gte=since))
    activity = _scoped(user, ActivityLog.objects.filter(timestamp__gte=since))
    events = _scoped(user, SecurityEvent.objects.filter(timestamp__gte=since))
    alerts = _scoped(user, Alert.objects.filter(created_at__gte=since))

    personas = (predictions.values("persona_label__key", "persona_label__label", "persona_label__color")
                .annotate(count=Count("id")).order_by("-count"))
    alert_counts = alerts.aggregate(**{s: Count("id", filter=Q(severity=s)) for s in Severity.values})
    return {
        "persona_distribution": [{"key": p["persona_label__key"], "label": p["persona_label__label"],
                                  "color": p["persona_label__color"], "count": p["count"]} for p in personas],
        "activity_trend": _daily(activity, "timestamp", start, today),
        "prediction_trend": _daily(predictions, "created_at", start, today),
        "security_events_by_type": [{"event_type": r["event_type"], "count": r["count"]} for r in
                                    events.values("event_type").annotate(count=Count("id")).order_by("-count")],
        "alerts_by_severity": [{"severity": s, "count": alert_counts[s]} for s in Severity.values],
        "activity_by_action": [{"action": r["action"], "count": r["count"]} for r in
                               activity.values("action").annotate(count=Count("id")).order_by("-count")[:10]],
    }


def recent_activity(user, limit: int = 8):
    return _scoped(user, ActivityLog.objects.select_related("user")).order_by("-timestamp")[:limit]


def recent_alerts(user, limit: int = 6):
    return _scoped(user, Alert.objects.select_related("user", "acknowledged_by", "resolved_by")).order_by("-created_at")[:limit]

