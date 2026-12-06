"""Administrators are emailed about serious alerts; users about protective actions on their account."""
import pytest
from django.core import mail
from rest_framework.test import APIClient

from notifications.models import EmailLog
from notifications.services import alert_needs_email


def fail_login(client, identifier="ali"):
    return client.post("/api/auth/login/", {"identifier": identifier, "password": "wrong-password"}, format="json")


@pytest.mark.parametrize("severity,expected", [("LOW", False), ("MEDIUM", False), ("HIGH", True), ("CRITICAL", True)])
def test_default_threshold_is_high(settings, severity, expected):
    settings.ALERT_EMAIL_MIN_SEVERITY = "HIGH"
    assert alert_needs_email(severity) is expected


@pytest.mark.django_db
def test_account_lockout_emails_admins_and_the_user(user, admin_user, django_user_model):
    django_user_model.objects.create_user("quiet_admin", "quiet@example.com", "S3cure!pass-2026", role="ADMIN", email_alerts=False)
    client = APIClient()
    for _ in range(5):
        fail_login(client)
    to_admins = [m for m in mail.outbox if m.subject.startswith("[HIGH]")]
    assert [m.to for m in to_admins] == [["admin@example.com"]]  # opted-out admin gets nothing
    assert "Repeated failed sign-ins" in to_admins[0].subject and "/alerts" in to_admins[0].body
    notice = [m for m in mail.outbox if m.to == ["ali@example.com"]]
    assert notice and "locked" in notice[0].subject
    assert EmailLog.objects.filter(kind="SECURITY_ALERT", status="SENT").count() == 1


@pytest.mark.django_db
def test_hourly_cap_protects_the_mailbox(settings, user, admin_user):
    settings.ALERT_EMAIL_MAX_PER_HOUR = 0
    for _ in range(5):
        fail_login(APIClient())
    assert not [m for m in mail.outbox if m.subject.startswith("[HIGH]")]


@pytest.mark.django_db
def test_extra_recipients_receive_alerts(settings, user):
    settings.ALERT_EMAIL_EXTRA_RECIPIENTS = ["soc@example.com"]
    for _ in range(5):
        fail_login(APIClient())
    assert any(m.to == ["soc@example.com"] for m in mail.outbox)


@pytest.mark.django_db
def test_failed_delivery_is_recorded_not_raised(settings, user, admin_user):
    settings.EMAIL_BACKEND = "notifications.tests.test_alert_emails.BrokenBackend"
    for _ in range(5):
        res = fail_login(APIClient())
    assert res.status_code in (401, 403)  # the sign-in request itself still answers normally
    assert EmailLog.objects.filter(status="FAILED").exists()


@pytest.mark.django_db
def test_email_log_is_admin_only(user_client, admin_client):
    assert user_client.get("/api/notifications/emails/").status_code == 403
    assert admin_client.get("/api/notifications/emails/").status_code == 200


def test_brevo_payload_prefers_html():
    from django.core.mail import EmailMultiAlternatives

    from notifications.backends import build_payload

    msg = EmailMultiAlternatives("Hi", "plain", "Secure Persona <noreply@example.com>", ["a@example.com"])
    msg.attach_alternative("<b>html</b>", "text/html")
    payload = build_payload(msg)
    assert payload["sender"] == {"name": "Secure Persona", "email": "noreply@example.com"}
    assert payload["to"] == [{"email": "a@example.com"}] and payload["htmlContent"] == "<b>html</b>"
    assert "textContent" not in payload


class BrokenBackend:
    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, messages):
        raise ConnectionRefusedError("SMTP unavailable")

    def open(self):
        pass

    def close(self):
        pass
