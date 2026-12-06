"""Detection rules (configurable thresholds) and the security events they produce."""
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from common.choices import ActionTaken, EventStatus, SecurityEventType, Severity


class RuleCode(models.TextChoices):
    FAILED_LOGIN_BURST = "FAILED_LOGIN_BURST", "Repeated failed sign-ins"
    UNAUTHORIZED_BURST = "UNAUTHORIZED_BURST", "Repeated unauthorised requests"
    CONFIDENTIAL_DENIED = "CONFIDENTIAL_DENIED", "Confidential file access denied"
    HIGHLY_CONFIDENTIAL_DENIED = "HIGHLY_CONFIDENTIAL_DENIED", "Highly confidential file access denied"
    SENSITIVE_ACCESS_AUDIT = "SENSITIVE_ACCESS_AUDIT", "Highly confidential file accessed"
    EXCESSIVE_DOWNLOADS = "EXCESSIVE_DOWNLOADS", "Excessive downloads"
    SUSPICIOUS_UPLOAD = "SUSPICIOUS_UPLOAD", "Suspicious uploads"
    BULK_EXPORT = "BULK_EXPORT", "Bulk data export"
    ABNORMAL_ACTIVITY = "ABNORMAL_ACTIVITY", "Abnormal activity volume"
    TOKEN_REUSE = "TOKEN_REUSE", "Refresh token reuse"
    SHARE_POLICY_VIOLATION = "SHARE_POLICY_VIOLATION", "File share blocked by policy"
    EXCESSIVE_SHARING = "EXCESSIVE_SHARING", "Excessive file sharing"


class DetectionRule(models.Model):
    """One configurable DLP rule. The engine reads thresholds from here at evaluation time."""

    code = models.CharField(max_length=40, choices=RuleCode.choices)
    # Null = the platform default. An organisation that tunes a rule gets its own copy (override).
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=300, blank=True)
    threshold = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    window_minutes = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    cooldown_minutes = models.PositiveIntegerField(default=0)
    severity = models.CharField(max_length=10, choices=Severity.choices)
    is_enabled = models.BooleanField(default=True)
    parameters = models.JSONField(default=dict, blank=True, help_text="Rule-specific extra settings.")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_rule_per_org")]

    def __str__(self) -> str:
        return self.name


class SecurityEvent(models.Model):
    """
    A rule firing (or a policy decision). Repeated hits of the same rule for the same subject
    inside the rule's cooldown increase `hit_count` on the existing event instead of creating
    new rows (Decision D6: avoids alert floods).
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="security_events")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    activity = models.ForeignKey("activity.ActivityLog", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="security_events")
    rule = models.ForeignKey(DetectionRule, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")
    event_type = models.CharField(max_length=30, choices=SecurityEventType.choices)
    resource = models.CharField(max_length=255, blank=True)
    severity = models.CharField(max_length=10, choices=Severity.choices)
    description = models.TextField()
    source_ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)
    status = models.CharField(max_length=15, choices=EventStatus.choices, default=EventStatus.OPEN)
    action_taken = models.CharField(max_length=15, choices=ActionTaken.choices, default=ActionTaken.LOGGED)
    metadata = models.JSONField(default=dict, blank=True)
    hit_count = models.PositiveIntegerField(default=1)
    timestamp = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["user", "event_type", "timestamp"], name="sev_user_type_time_idx"),
            models.Index(fields=["source_ip", "event_type", "timestamp"], name="sev_ip_type_time_idx"),
            models.Index(fields=["rule", "last_seen_at"], name="sev_rule_seen_idx"),
            models.Index(fields=["severity", "timestamp"], name="sev_sev_time_idx"),
            models.Index(fields=["status"], name="sev_status_idx"),
            models.Index(fields=["organization", "timestamp"], name="sev_org_time_idx"),
        ]

    @property
    def rule_code(self) -> str | None:
        return self.rule.code if self.rule_id else None

    def __str__(self) -> str:
        return f"{self.event_type} ({self.severity}) #{self.pk}"
