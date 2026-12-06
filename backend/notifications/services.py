"""
Sending email. Every message is rendered from a template (HTML + plain text), recorded in
EmailLog, and delivered:

* asynchronously (EMAIL_ASYNC=True, default): after the database transaction commits, on a small
  background thread pool, so a slow mail server never delays the user's request;
* synchronously (EMAIL_ASYNC=False): straight away (tests, management commands).

A delivery failure is logged and recorded as FAILED; it never breaks the request that caused it.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from email.utils import make_msgid

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import close_old_connections, transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .models import EmailKind, EmailLog, EmailStatus

logger = logging.getLogger("notifications")
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="email")


def _context(extra: dict) -> dict:
    return {"app_name": "Secure Persona", "frontend_url": settings.FRONTEND_URL.rstrip("/"), "year": timezone.now().year, **extra}


def _org_of(obj):
    """The organisation for branding/scoping an email: an Organization, or anything with .organization."""
    if obj is None:
        return None
    if obj.__class__.__name__ == "Organization":
        return obj
    return obj.organization if getattr(obj, "organization_id", None) else None


def send_email(kind: str, to: str, subject: str, template: str, context: dict, *, related_alert_id: int | None = None,
               organization=None) -> EmailLog:
    org = _org_of(organization)
    ctx = _context({"org": org, "brand_color": org.primary_color if org else "#2563eb", **context})
    if org is not None:
        ctx["app_name"] = f"{org.name} · Secure Persona"
    text = render_to_string(f"emails/{template}.txt", ctx)
    html = render_to_string(f"emails/{template}.html", ctx)
    log = EmailLog.objects.create(kind=kind, to_email=to, subject=subject[:200], related_alert_id=related_alert_id,
                                  organization_id=org.pk if org else None)

    def deliver():
        try:
            # A stable, non-secret ID lets the operator trace this exact message in Gmail.
            message_id = make_msgid()
            message = EmailMultiAlternatives(
                subject, text, settings.DEFAULT_FROM_EMAIL, [to],
                headers={"Message-ID": message_id},
            )
            # Simplify password reset delivery while diagnosing mail filtering.
            # Keep the HTML version for other notification types.
            if kind != EmailKind.PASSWORD_RESET:
                message.attach_alternative(html, "text/html")
            sent_count = message.send(fail_silently=False)
            if sent_count != 1:
                raise RuntimeError(f"Email backend reported {sent_count} messages sent; expected 1.")
            EmailLog.objects.filter(pk=log.pk).update(status=EmailStatus.SENT, sent_at=timezone.now(), error="")
            logger.info("Email %s accepted by configured backend; log_id=%s message_id=%s",
                        kind, log.pk, message_id)
        except Exception as exc:  # noqa: BLE001 - email must never break the caller
            logger.warning("Email %s to %s failed: %s", kind, to, exc.__class__.__name__)
            EmailLog.objects.filter(pk=log.pk).update(status=EmailStatus.FAILED, error=str(exc)[:300])

    if getattr(settings, "EMAIL_ASYNC", True):
        def run_in_background():
            def job():
                try:
                    deliver()
                finally:
                    close_old_connections()  # the worker thread has its own DB connection
            _pool.submit(job)
        transaction.on_commit(run_in_background)
    else:
        deliver()
    return log


def recently_sent(kind: str, to: str, seconds: int = 60) -> bool:
    """True if this kind of email went to this address in the last `seconds` (per-address resend cooldown)."""
    since = timezone.now() - timedelta(seconds=seconds)
    return EmailLog.objects.filter(kind=kind, to_email__iexact=to, created_at__gte=since).exists()


# ----------------------------------------------------------------------------- account emails
def send_verification_email(user) -> EmailLog:
    from accounts.verification import make_email_token

    link = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={make_email_token(user)}"
    return send_email(EmailKind.VERIFY_EMAIL, user.email, "Confirm your email address", "verify_email",
                      {"user": user, "link": link, "hours": settings.EMAIL_VERIFICATION_HOURS}, organization=user)


def send_password_reset_email(user) -> EmailLog:
    from accounts.verification import make_password_reset_params

    uid, token = make_password_reset_params(user)
    link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?uid={uid}&token={token}"
    return send_email(EmailKind.PASSWORD_RESET, user.email, "Reset your password", "password_reset",
                      {"user": user, "link": link, "minutes": settings.PASSWORD_RESET_TIMEOUT // 60}, organization=user)


def send_security_notice(user, title: str, lines: list[str]) -> EmailLog | None:
    """Tell a user about something security-relevant on their own account (lockout, sessions revoked)."""
    if not user or not user.email:
        return None
    return send_email(EmailKind.SECURITY_NOTICE, user.email, f"Security notice: {title}", "security_notice",
                      {"user": user, "title": title, "lines": lines}, organization=user)


def send_new_login_notice(user, *, ip: str | None, user_agent: str, method: str) -> EmailLog | None:
    if not getattr(settings, "NEW_LOGIN_EMAIL", True) or not user.email:
        return None
    return send_email(EmailKind.NEW_LOGIN, user.email, "New sign-in to your account", "new_login",
                      {"user": user, "ip": ip or "unknown", "user_agent": user_agent or "unknown device",
                       "method": method, "when": timezone.localtime()}, organization=user)


# ----------------------------------------------------------------------------- admin alerts
SEVERITY_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def alert_needs_email(severity: str) -> bool:
    minimum = getattr(settings, "ALERT_EMAIL_MIN_SEVERITY", "HIGH")
    try:
        return SEVERITY_ORDER.index(severity) >= SEVERITY_ORDER.index(minimum)
    except ValueError:
        return False


def admin_alert_recipients(organization_id=None) -> list[str]:
    """
    The administrators of the organisation where the alert happened (never another company's).
    Alerts with no organisation (e.g. password guessing against unknown usernames) go to the
    platform operators and to ALERT_EMAIL_EXTRA_RECIPIENTS.
    """
    from django.contrib.auth import get_user_model

    User = get_user_model()
    admins = User.objects.filter(is_active=True, email_alerts=True, email_verified=True).exclude(email="")
    if organization_id is not None:
        admins = admins.filter(role="ADMIN", organization_id=organization_id)
    else:
        admins = admins.filter(organization__isnull=True).filter(role="ADMIN")
    emails = {u.email.lower() for u in admins}
    if organization_id is None:
        emails.update(e.strip().lower() for e in getattr(settings, "ALERT_EMAIL_EXTRA_RECIPIENTS", []) if e.strip())
    return sorted(emails)


def notify_admins_of_alert(alert) -> int:
    """Email every opted-in administrator about a new alert. Returns the number of emails queued."""
    if not alert_needs_email(alert.severity):
        return 0
    hour_ago = timezone.now() - timedelta(hours=1)
    budget = settings.ALERT_EMAIL_MAX_PER_HOUR - EmailLog.objects.filter(
        kind=EmailKind.SECURITY_ALERT, created_at__gte=hour_ago, organization_id=alert.organization_id).count()
    recipients = admin_alert_recipients(alert.organization_id)
    if budget <= 0 or not recipients:
        if budget <= 0:
            logger.warning("Alert email budget for this hour is used up; alert #%s was not emailed.", alert.pk)
        return 0
    event = alert.security_event
    context = {
        "alert": alert, "who": alert.user.username if alert.user_id else "unknown user",
        "ip": getattr(event, "source_ip", None) or "unknown", "rule": getattr(event, "rule_code", "") if event else "",
        "link": f"{settings.FRONTEND_URL.rstrip('/')}/alerts", "when": timezone.localtime(alert.created_at),
    }
    subject = f"[{alert.severity}] {alert.title}"
    for to in recipients[:budget]:
        send_email(EmailKind.SECURITY_ALERT, to, subject, "security_alert", context, related_alert_id=alert.pk,
                   organization=alert.organization if alert.organization_id else None)
    return min(len(recipients), budget)


# ----------------------------------------------------------------------------- organisations & sharing
def send_invitation_email(invitation) -> EmailLog:
    from organizations.services import invite_link

    org = invitation.organization
    inviter = invitation.invited_by
    return send_email(
        EmailKind.INVITATION, invitation.email, f"You're invited to join {org.name}", "invitation",
        {"org": org, "inviter": (inviter.get_full_name() or inviter.username) if inviter else org.name,
         "role": "an administrator" if invitation.role == "ADMIN" else "a member",
         "link": invite_link(invitation.token), "expires": timezone.localtime(invitation.expires_at)},
        organization=org)


def send_file_shared_email(share) -> EmailLog | None:
    recipient = share.recipient
    if not recipient.email:
        return None
    sender = share.sender
    return send_email(
        EmailKind.FILE_SHARED, recipient.email, f"{sender.get_full_name() or sender.username} shared a file with you",
        "file_shared",
        {"user": recipient, "sender": sender.get_full_name() or sender.username, "file": share.file,
         "message": share.message, "expires": timezone.localtime(share.expires_at) if share.expires_at else None,
         "link": f"{settings.FRONTEND_URL.rstrip('/')}/shared"},
        organization=recipient)