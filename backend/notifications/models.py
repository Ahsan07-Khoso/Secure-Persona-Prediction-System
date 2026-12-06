"""Outbound email log: every message the system sends (or fails to send) is recorded for auditing."""
from django.db import models
from django.utils import timezone


class EmailKind(models.TextChoices):
    VERIFY_EMAIL = "VERIFY_EMAIL", "Email verification"
    PASSWORD_RESET = "PASSWORD_RESET", "Password reset"
    SECURITY_ALERT = "SECURITY_ALERT", "Security alert (admins)"
    SECURITY_NOTICE = "SECURITY_NOTICE", "Security notice (user)"
    NEW_LOGIN = "NEW_LOGIN", "New sign-in"
    INVITATION = "INVITATION", "Invitation to an organisation"
    FILE_SHARED = "FILE_SHARED", "File shared with you"


class EmailStatus(models.TextChoices):
    QUEUED = "QUEUED", "Queued"
    SENT = "SENT", "Sent"
    FAILED = "FAILED", "Failed"


class EmailLog(models.Model):
    kind = models.CharField(max_length=20, choices=EmailKind.choices)
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    to_email = models.EmailField()
    subject = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=EmailStatus.choices, default=EmailStatus.QUEUED)
    error = models.CharField(max_length=300, blank=True)  # a short reason only; never credentials
    related_alert_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["kind", "created_at"], name="email_kind_time_idx")]

    def __str__(self) -> str:
        return f"{self.kind} -> {self.to_email} ({self.status})"
