"""Alerts raised for human review, with an acknowledge -> resolve workflow."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from common.choices import AlertStatus, SecurityEventType, Severity


class Alert(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="alerts")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    security_event = models.ForeignKey("data_protection.SecurityEvent", null=True, blank=True,
                                       on_delete=models.SET_NULL, related_name="alerts")
    related_activity = models.ForeignKey("activity.ActivityLog", null=True, blank=True, on_delete=models.SET_NULL,
                                         related_name="+")
    alert_type = models.CharField(max_length=30, choices=SecurityEventType.choices)
    title = models.CharField(max_length=200)
    message = models.TextField()
    severity = models.CharField(max_length=10, choices=Severity.choices)
    status = models.CharField(max_length=15, choices=AlertStatus.choices, default=AlertStatus.NEW)
    acknowledged_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+")
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "severity"], name="alert_status_sev_idx"),
            models.Index(fields=["user", "created_at"], name="alert_user_time_idx"),
            models.Index(fields=["created_at"], name="alert_time_idx"),
            models.Index(fields=["organization", "status"], name="alert_org_status_idx"),
        ]

    @property
    def is_open(self) -> bool:
        return self.status != AlertStatus.RESOLVED

    def __str__(self) -> str:
        return f"[{self.severity}] {self.title}"
