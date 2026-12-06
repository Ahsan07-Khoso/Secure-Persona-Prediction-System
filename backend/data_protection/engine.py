"""
Data leakage prevention (DLP) / risk engine.

Hooks in the rest of the backend call one function per kind of event (failed login, unauthorised
request, download, upload, export, refresh-token reuse). Each function:

  1. loads its DetectionRule (thresholds are admin-editable; a disabled rule does nothing),
  2. counts matching ActivityLog rows in the rule's time window (indexed queries),
  3. if the threshold is met, records a SecurityEvent, raises the activity's severity and,
     where the rule says so, creates an Alert and takes an action (lock, revoke, block).

Repeats inside the rule's cooldown only increase the existing event's `hit_count`, so one
attacker can't flood the alert queue (Decision D6).

Detection failures are logged and never break the user's request. Blocking decisions that must
hold (e.g. denying a confidential file) are made by the caller's policy check, not by this module.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from activity.models import ActivityLog
from activity.services import record_activity
from alerts.services import create_alert_for_event
from common.choices import ActionTaken, ActivityAction, SecurityEventType, Sensitivity
from common.request import get_client_ip, get_user_agent

from .models import DetectionRule, RuleCode, SecurityEvent

logger = logging.getLogger("dlp.engine")


@dataclass
class Detection:
    """What the engine decided. `triggered` is False when the threshold wasn't reached."""

    triggered: bool = False
    event: SecurityEvent | None = None
    new_event: bool = False
    alert_created: bool = False
    blocked: bool = False


NOT_TRIGGERED = Detection()


# ----------------------------------------------------------------------------- helpers
def get_rule(code: str, user=None) -> DetectionRule | None:
    """
    The rule that applies to `user`'s organisation: its own override if it tuned the rule,
    otherwise the platform default. None when the applicable rule is disabled.
    """
    from common.tenancy import org_id_of

    org_id = org_id_of(user)
    rule = None
    if org_id is not None:
        rule = DetectionRule.objects.filter(code=code, organization_id=org_id).first()
    if rule is None:
        rule = DetectionRule.objects.filter(code=code, organization__isnull=True).first()
    return rule if rule is not None and rule.is_enabled else None


def count_recent(action: str, minutes: int, *, user=None, ip: str | None = None, extra: Q | None = None) -> int:
    since = timezone.now() - timedelta(minutes=minutes)
    qs = ActivityLog.objects.filter(action=action, timestamp__gte=since)
    if user is not None:
        qs = qs.filter(user=user)
    if ip is not None:
        qs = qs.filter(ip_address=ip)
    if extra is not None:
        qs = qs.filter(extra)
    return qs.count()


def _raise_activity_severity(activity: ActivityLog | None, severity: str) -> None:
    if activity is not None:
        ActivityLog.objects.filter(pk=activity.pk).update(severity=severity)  # the one allowed change


@transaction.atomic
def raise_event(
    rule: DetectionRule, *, event_type: str, description: str, request=None, user=None, ip: str | None = None,
    resource: str = "", activity: ActivityLog | None = None, action_taken: str = ActionTaken.ALERTED,
    metadata: dict | None = None,
) -> Detection:
    """Create (or, inside the cooldown, update) a SecurityEvent and its Alert."""
    now = timezone.now()
    ip = ip or (get_client_ip(request) if request is not None else None)
    if user is not None and not getattr(user, "is_authenticated", True):
        user = None
    alert_enabled = rule.parameters.get("alert", True)
    if not alert_enabled and action_taken == ActionTaken.ALERTED:
        action_taken = ActionTaken.LOGGED

    existing = None
    if rule.cooldown_minutes > 0:
        subject = Q(user=user) if user is not None else Q(user__isnull=True, source_ip=ip)
        existing = (SecurityEvent.objects.select_for_update()
                    .filter(subject, rule=rule, resource=resource, last_seen_at__gte=now - timedelta(minutes=rule.cooldown_minutes))
                    .order_by("-last_seen_at").first())

    if existing is not None:
        existing.hit_count += 1
        existing.last_seen_at = now
        existing.metadata = {**existing.metadata, "last_hit": metadata or {}}
        existing.save(update_fields=["hit_count", "last_seen_at", "metadata"])
        _raise_activity_severity(activity, rule.severity)
        return Detection(triggered=True, event=existing, blocked=action_taken == ActionTaken.BLOCKED)

    event = SecurityEvent.objects.create(
        user=user, organization_id=getattr(user, "organization_id", None) or rule.organization_id, activity=activity, rule=rule, event_type=event_type, resource=resource[:255],
        severity=rule.severity, description=description, source_ip=ip,
        user_agent=get_user_agent(request) if request is not None else "",
        action_taken=action_taken, metadata=metadata or {}, timestamp=now, last_seen_at=now,
    )
    _raise_activity_severity(activity, rule.severity)
    record_activity(ActivityAction.SECURITY_EVENT, request=request, user=user, severity=rule.severity,
                    description=f"{rule.name}: {description}"[:255],
                    metadata={"security_event_id": event.pk, "rule": rule.code})
    alert = create_alert_for_event(event) if alert_enabled else None
    logger.warning("DLP rule %s fired (event %s, user=%s, ip=%s)", rule.code, event.pk, getattr(user, "pk", None), ip)
    return Detection(triggered=True, event=event, new_event=True, alert_created=alert is not None,
                     blocked=action_taken == ActionTaken.BLOCKED)


def _notify_user(user, title: str, lines: list[str]) -> None:
    """Email the affected user about a protective action on their account. Never raises."""
    try:
        from notifications.services import send_security_notice

        send_security_notice(user, title, lines)
    except Exception:  # noqa: BLE001
        logger.exception("Could not queue security notice for user %s", getattr(user, "pk", None))


def _safe(fn):
    """Detection must never break the request that triggered it."""
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:  # noqa: BLE001
            logger.exception("DLP evaluation failed in %s", fn.__name__)
            return NOT_TRIGGERED
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


# ----------------------------------------------------------------------------- rules
@_safe
def on_failed_login(request, *, user=None, activity: ActivityLog | None = None) -> Detection:
    """FAILED_LOGIN_BURST: too many failures for one account (locks it) or from one IP address."""
    rule = get_rule(RuleCode.FAILED_LOGIN_BURST, user)
    if rule is None:
        return NOT_TRIGGERED
    ip = get_client_ip(request)
    if user is not None:
        failures = count_recent(ActivityAction.LOGIN_FAILED, rule.window_minutes, user=user)
        if failures >= rule.threshold:
            lock_minutes = int(rule.parameters.get("lock_minutes", 15))
            lock_until = timezone.now() + timedelta(minutes=lock_minutes)
            if not user.locked_until or user.locked_until < lock_until:
                type(user).objects.filter(pk=user.pk).update(locked_until=lock_until)
            detection = raise_event(rule, event_type=SecurityEventType.MULTIPLE_FAILED_ATTEMPTS, request=request, user=user,
                                    activity=activity, action_taken=ActionTaken.ACCOUNT_LOCKED,
                                    description=f"{failures} failed sign-ins for '{user.username}' in {rule.window_minutes} min; "
                                                f"account locked for {lock_minutes} min.",
                                    metadata={"failures": failures, "locked_until": lock_until.isoformat()})
            if detection.new_event:
                _notify_user(user, "Your account was temporarily locked",
                             [f"There were {failures} failed sign-in attempts on your account, so it is locked for "
                              f"{lock_minutes} minutes.",
                              "If this was you, wait and try again, or reset your password. If not, someone may be "
                              "guessing your password: reset it and turn on two-factor authentication."])
            return detection
    if ip:
        failures = count_recent(ActivityAction.LOGIN_FAILED, rule.window_minutes, ip=ip)
        if failures >= rule.threshold:
            return raise_event(rule, event_type=SecurityEventType.MULTIPLE_FAILED_ATTEMPTS, request=request, ip=ip,
                               activity=activity,
                               description=f"{failures} failed sign-ins from {ip} in {rule.window_minutes} min "
                                           f"(possible password guessing across accounts).",
                               metadata={"failures": failures})
    return NOT_TRIGGERED


@_safe
def on_unauthorized_request(request, *, activity: ActivityLog | None = None) -> Detection:
    """UNAUTHORIZED_BURST: repeated 401/403/429 responses for one user or IP address."""
    user = request.user if getattr(request, "user", None) is not None and request.user.is_authenticated else None
    rule = get_rule(RuleCode.UNAUTHORIZED_BURST, user)
    if rule is None:
        return NOT_TRIGGERED
    ip = get_client_ip(request)
    count = (count_recent(ActivityAction.UNAUTHORIZED_REQUEST, rule.window_minutes, user=user) if user
             else count_recent(ActivityAction.UNAUTHORIZED_REQUEST, rule.window_minutes, ip=ip, extra=Q(user__isnull=True)))
    if count < rule.threshold:
        return NOT_TRIGGERED
    who = f"'{user.username}'" if user else ip
    return raise_event(rule, event_type=SecurityEventType.UNAUTHORIZED_ACCESS, request=request, user=user, ip=ip,
                       activity=activity, description=f"{count} rejected requests from {who} in {rule.window_minutes} min.",
                       metadata={"rejected_requests": count, "last_endpoint": request.path[:255]})


@_safe
def on_token_reuse(request, *, user, jti: str) -> Detection:
    """TOKEN_REUSE: a rotated/revoked refresh token came back. Every session of the user is revoked."""
    from accounts.tokens import revoke_all_refresh_tokens

    rule = get_rule(RuleCode.TOKEN_REUSE, user)
    if rule is None or user is None:
        return NOT_TRIGGERED
    revoked = revoke_all_refresh_tokens(user)
    detection = raise_event(rule, event_type=SecurityEventType.TOKEN_ABUSE, request=request, user=user,
                            action_taken=ActionTaken.BLOCKED,
                            description=f"A previously used refresh token for '{user.username}' was presented again. "
                                        f"All {revoked} active session(s) were revoked; the user must sign in again.",
                            metadata={"jti": jti[:64], "sessions_revoked": revoked})
    _notify_user(user, "You were signed out everywhere",
                 ["We detected an old sign-in token for your account being used again, which can mean it was stolen.",
                  "To protect you, every device was signed out. Sign in again and consider changing your password."])
    return detection


@_safe
def on_export(request, *, rows: int, resource: str, activity: ActivityLog | None = None) -> Detection:
    """BULK_EXPORT: too many exports in the window, or a single export above the row limit."""
    rule = get_rule(RuleCode.BULK_EXPORT, request.user)
    if rule is None:
        return NOT_TRIGGERED
    exports = count_recent(ActivityAction.DATA_EXPORT, rule.window_minutes, user=request.user)
    max_rows = int(rule.parameters.get("max_rows", 5000))
    if exports < rule.threshold and rows <= max_rows:
        return NOT_TRIGGERED
    reason = (f"{rows} rows in one export (limit {max_rows})" if rows > max_rows
              else f"{exports} exports in {rule.window_minutes} min")
    return raise_event(rule, event_type=SecurityEventType.DATA_EXPORT, request=request, user=request.user,
                       activity=activity, resource=resource,
                       description=f"Bulk export of {resource} by '{request.user.username}': {reason}.",
                       metadata={"exports_in_window": exports, "rows": rows})


def download_blocked(user) -> bool:
    """If EXCESSIVE_DOWNLOADS is configured to block, refuse downloads while its event is still in cooldown."""
    rule = get_rule(RuleCode.EXCESSIVE_DOWNLOADS, user)
    if rule is None or not rule.parameters.get("block_during_window", False):
        return False
    since = timezone.now() - timedelta(minutes=max(rule.cooldown_minutes, rule.window_minutes))
    return SecurityEvent.objects.filter(rule=rule, user=user, last_seen_at__gte=since).exists()


@_safe
def on_download(request, *, file, activity: ActivityLog | None = None) -> Detection:
    """EXCESSIVE_DOWNLOADS for everyone; SENSITIVE_ACCESS_AUDIT for highly confidential files."""
    result = NOT_TRIGGERED
    if file.sensitivity == Sensitivity.HIGHLY_CONFIDENTIAL:
        audit = get_rule(RuleCode.SENSITIVE_ACCESS_AUDIT, request.user)
        if audit is not None:
            result = raise_event(audit, event_type=SecurityEventType.SENSITIVE_FILE_ACCESS, request=request,
                                 user=request.user, activity=activity, resource=f"file:{file.pk}",
                                 action_taken=ActionTaken.LOGGED,
                                 description=f"'{request.user.username}' downloaded highly confidential file "
                                             f"'{file.original_filename}'.")
    rule = get_rule(RuleCode.EXCESSIVE_DOWNLOADS, request.user)
    if rule is None:
        return result
    downloads = count_recent(ActivityAction.FILE_DOWNLOAD, rule.window_minutes, user=request.user)
    if downloads < rule.threshold:
        return result
    return raise_event(rule, event_type=SecurityEventType.SUSPICIOUS_DOWNLOAD, request=request, user=request.user,
                       activity=activity,
                       description=f"'{request.user.username}' downloaded {downloads} files in {rule.window_minutes} min.",
                       metadata={"downloads": downloads, "last_file_id": file.pk})


@_safe
def on_denied_file_access(request, *, file, activity: ActivityLog | None = None) -> Detection:
    """CONFIDENTIAL_DENIED / HIGHLY_CONFIDENTIAL_DENIED: someone tried to open a file they may not."""
    code = (RuleCode.HIGHLY_CONFIDENTIAL_DENIED if file.sensitivity == Sensitivity.HIGHLY_CONFIDENTIAL
            else RuleCode.CONFIDENTIAL_DENIED)
    rule = get_rule(code, request.user if request.user.is_authenticated else None)
    if rule is None:
        return Detection(blocked=True)
    user = request.user if request.user.is_authenticated else None
    who = f"'{user.username}'" if user else "An anonymous client"
    return raise_event(rule, event_type=SecurityEventType.UNAUTHORIZED_ACCESS, request=request, user=user,
                       activity=activity, resource=f"file:{file.pk}", action_taken=ActionTaken.BLOCKED,
                       description=f"{who} tried to access {file.get_sensitivity_display().lower()} file "
                                   f"'{file.original_filename}' owned by '{file.owner.username}'. Request blocked.",
                       metadata={"file_id": file.pk, "sensitivity": file.sensitivity})


@_safe
def on_upload(request, *, rejected_reason: str | None = None, activity: ActivityLog | None = None) -> Detection:
    """SUSPICIOUS_UPLOAD: any rejected (disguised/blocked) file, or too many uploads in the window."""
    rule = get_rule(RuleCode.SUSPICIOUS_UPLOAD, request.user)
    if rule is None:
        return NOT_TRIGGERED
    if rejected_reason:
        return raise_event(rule, event_type=SecurityEventType.SUSPICIOUS_UPLOAD, request=request, user=request.user,
                           activity=activity, action_taken=ActionTaken.BLOCKED,
                           description=f"Upload by '{request.user.username}' rejected: {rejected_reason}",
                           metadata={"reason": rejected_reason})
    uploads = count_recent(ActivityAction.FILE_UPLOAD, rule.window_minutes, user=request.user)
    if uploads < rule.threshold:
        return NOT_TRIGGERED
    return raise_event(rule, event_type=SecurityEventType.SUSPICIOUS_UPLOAD, request=request, user=request.user,
                       activity=activity,
                       description=f"'{request.user.username}' uploaded {uploads} files in {rule.window_minutes} min.",
                       metadata={"uploads": uploads})


def evaluate_abnormal_activity(user) -> Detection:
    """ABNORMAL_ACTIVITY: the user's last hour is far above their own baseline (threshold = z-score)."""
    from .behavior import analyse

    rule = get_rule(RuleCode.ABNORMAL_ACTIVITY, user)
    if rule is None:
        return NOT_TRIGGERED
    profile = analyse(user, window_hours=24, baseline_days=int(rule.parameters.get("baseline_days", 14)),
                      min_history_days=int(rule.parameters.get("min_history_days", 7)))
    if profile.anomaly_score is None or profile.anomaly_score < rule.threshold:
        return NOT_TRIGGERED
    return raise_event(rule, event_type=SecurityEventType.ABNORMAL_ACTIVITY, user=user,
                       description=f"'{user.username}' recorded unusually many actions in the last hour "
                                   f"(z-score {profile.anomaly_score}, baseline {profile.baseline['mean_hourly']:.2f}/h).",
                       metadata={"anomaly_score": profile.anomaly_score, "baseline": profile.baseline})


@_safe
def on_share_blocked(request, *, file, recipient, reason: str, activity: ActivityLog | None = None) -> Detection:
    """SHARE_POLICY_VIOLATION: a share to someone who may not read the file was refused."""
    rule = get_rule(RuleCode.SHARE_POLICY_VIOLATION, request.user)
    if rule is None:
        return Detection(blocked=True)
    return raise_event(rule, event_type=SecurityEventType.DATA_LEAK_ATTEMPT, request=request, user=request.user,
                       activity=activity, resource=f"file:{file.pk}", action_taken=ActionTaken.BLOCKED,
                       description=f"'{request.user.username}' tried to share {file.get_sensitivity_display().lower()} file "
                                   f"'{file.original_filename}' with '{recipient.username}': {reason}. Share blocked.",
                       metadata={"file_id": file.pk, "recipient_id": recipient.pk, "reason": reason,
                                 "sensitivity": file.sensitivity})


@_safe
def on_share(request, *, shares: int, activity: ActivityLog | None = None) -> Detection:
    """EXCESSIVE_SHARING: many files shared by one user in the window."""
    rule = get_rule(RuleCode.EXCESSIVE_SHARING, request.user)
    if rule is None:
        return NOT_TRIGGERED
    count = count_recent(ActivityAction.FILE_SHARE, rule.window_minutes, user=request.user)
    if count < rule.threshold:
        return NOT_TRIGGERED
    return raise_event(rule, event_type=SecurityEventType.EXCESSIVE_SHARING, request=request, user=request.user,
                       activity=activity,
                       description=f"'{request.user.username}' shared {count} files in {rule.window_minutes} min.",
                       metadata={"shares_in_window": count, "last_batch": shares})
