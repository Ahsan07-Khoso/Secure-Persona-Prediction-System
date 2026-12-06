"""Creating alerts from security events. The acknowledge/resolve workflow is added in Phase 12."""
from common.choices import SecurityEventType

from .models import Alert

TITLES = {
    SecurityEventType.MULTIPLE_FAILED_ATTEMPTS: "Repeated failed sign-ins",
    SecurityEventType.UNAUTHORIZED_ACCESS: "Unauthorised access attempt",
    SecurityEventType.SUSPICIOUS_DOWNLOAD: "Unusual number of downloads",
    SecurityEventType.SUSPICIOUS_UPLOAD: "Suspicious upload activity",
    SecurityEventType.SENSITIVE_FILE_ACCESS: "Highly confidential file accessed",
    SecurityEventType.ABNORMAL_ACTIVITY: "Abnormal activity volume",
    SecurityEventType.DATA_EXPORT: "Bulk data export",
    SecurityEventType.TOKEN_ABUSE: "Session token reused",
    SecurityEventType.DATA_LEAK_ATTEMPT: "Blocked attempt to share data",
    SecurityEventType.EXCESSIVE_SHARING: "Unusual amount of file sharing",
}


def create_alert_for_event(event) -> Alert:
    who = event.user.username if event.user_id else (event.source_ip or "unknown source")
    alert = Alert.objects.create(
        user=event.user,
        organization_id=event.organization_id,
        security_event=event,
        related_activity=event.activity,
        alert_type=event.event_type,
        title=f"{TITLES.get(event.event_type, 'Security event')}: {who}",
        message=event.description,
        severity=event.severity,
    )
    _email_admins(alert)
    return alert


def _email_admins(alert: Alert) -> None:
    """HIGH/CRITICAL alerts are emailed to administrators (notifications/services.py). Never raises."""
    import logging

    try:
        from notifications.services import notify_admins_of_alert

        notify_admins_of_alert(alert)
    except Exception:  # noqa: BLE001 - an email problem must not stop the alert being recorded
        logging.getLogger("alerts").exception("Could not queue alert email for alert #%s", alert.pk)


# ----------------------------------------------------------------------------- workflow (Phase 12)
from django.db import transaction  # noqa: E402
from django.utils import timezone  # noqa: E402

from activity.services import record_activity  # noqa: E402
from common.choices import ActivityAction, AlertStatus, EventStatus  # noqa: E402
from common.exceptions import InvalidState  # noqa: E402

# Allowed transitions: NEW -> ACKNOWLEDGED -> RESOLVED, or NEW -> RESOLVED directly.
TRANSITIONS = {
    AlertStatus.NEW: {AlertStatus.ACKNOWLEDGED, AlertStatus.RESOLVED},
    AlertStatus.ACKNOWLEDGED: {AlertStatus.RESOLVED},
    AlertStatus.RESOLVED: set(),
}


def _locked(alert_id: int) -> Alert:
    return Alert.objects.select_for_update().select_related("security_event").get(pk=alert_id)


def _check(alert: Alert, target: str) -> None:
    if target not in TRANSITIONS[alert.status]:
        raise InvalidState(f"This alert is already {alert.get_status_display().lower()}; it can't be "
                           f"{'acknowledged' if target == AlertStatus.ACKNOWLEDGED else 'resolved'} again.")


@transaction.atomic
def acknowledge_alert(alert_id: int, *, by, request=None) -> Alert:
    alert = _locked(alert_id)  # row lock: two admins can't act on the same alert at once
    _check(alert, AlertStatus.ACKNOWLEDGED)
    alert.status = AlertStatus.ACKNOWLEDGED
    alert.acknowledged_by = by
    alert.acknowledged_at = timezone.now()
    alert.save(update_fields=["status", "acknowledged_by", "acknowledged_at"])
    if alert.security_event_id and alert.security_event.status == EventStatus.OPEN:
        type(alert.security_event).objects.filter(pk=alert.security_event_id).update(status=EventStatus.INVESTIGATING)
    record_activity(ActivityAction.ALERT_MANAGEMENT, request=request, user=by, status_code=200,
                    description=f"Acknowledged alert #{alert.pk}: {alert.title}"[:255], metadata={"alert_id": alert.pk})
    return alert


@transaction.atomic
def resolve_alert(alert_id: int, *, by, note: str, request=None) -> Alert:
    note = (note or "").strip()
    if not note:
        from rest_framework.exceptions import ValidationError
        raise ValidationError({"resolution_note": ["Describe what was done, so the resolution is auditable."]})
    alert = _locked(alert_id)
    _check(alert, AlertStatus.RESOLVED)
    now = timezone.now()
    if alert.acknowledged_at is None:  # resolving directly also counts as acknowledging
        alert.acknowledged_by, alert.acknowledged_at = by, now
    alert.status = AlertStatus.RESOLVED
    alert.resolved_by, alert.resolved_at, alert.resolution_note = by, now, note[:2000]
    alert.save(update_fields=["status", "acknowledged_by", "acknowledged_at", "resolved_by", "resolved_at", "resolution_note"])

    # Close the linked security event once none of its alerts remain open.
    if alert.security_event_id and not Alert.objects.filter(security_event_id=alert.security_event_id).exclude(
            status=AlertStatus.RESOLVED).exists():
        type(alert.security_event).objects.filter(pk=alert.security_event_id).update(status=EventStatus.CLOSED)
    record_activity(ActivityAction.ALERT_MANAGEMENT, request=request, user=by, status_code=200,
                    description=f"Resolved alert #{alert.pk}: {alert.title}"[:255],
                    metadata={"alert_id": alert.pk, "note_length": len(note)})
    return alert
