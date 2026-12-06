"""Append-only audit trail of user and system actions."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from common.choices import ActivityAction, ActivitySeverity
from common.logging import redact_mapping


class ActivityLog(models.Model):
    """
    One row per recorded action. Rows are append-only: saving an existing instance or deleting
    raises an error. The DLP engine may raise `severity` afterwards through a queryset update
    (ActivityLog.objects.filter(pk=...).update(severity=...)), which is the only allowed change.
    Passwords and tokens are stripped from `metadata` before saving.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="activity_logs")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    action = models.CharField(max_length=30, choices=ActivityAction.choices)
    description = models.CharField(max_length=255)
    severity = models.CharField(max_length=10, choices=ActivitySeverity.choices, default=ActivitySeverity.INFO)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    endpoint = models.CharField(max_length=255, blank=True)
    http_method = models.CharField(max_length=10, blank=True)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    timestamp = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["user", "timestamp"], name="act_user_time_idx"),
            models.Index(fields=["action", "timestamp"], name="act_action_time_idx"),
            models.Index(fields=["ip_address", "action", "timestamp"], name="act_ip_action_time_idx"),
            models.Index(fields=["severity", "timestamp"], name="act_sev_time_idx"),
            models.Index(fields=["timestamp"], name="act_time_idx"),
            models.Index(fields=["organization", "timestamp"], name="act_org_time_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None and not kwargs.pop("_allow_update", False):
            raise PermissionError("Activity logs are append-only.")
        self.metadata = redact_mapping(self.metadata or {})
        self.description = (self.description or "")[:255]
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Activity logs cannot be deleted.")

    def __str__(self) -> str:
        return f"{self.timestamp:%Y-%m-%d %H:%M} {self.action} {self.user_id or '-'}"
