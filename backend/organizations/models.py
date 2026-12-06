"""
Organisations (tenants). One deployment serves many companies; each company's users and data are
isolated from every other company's (common/tenancy.py).
"""
import secrets

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

hex_color = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Enter a hex colour such as #2563EB.")


def new_invite_code() -> str:
    return secrets.token_urlsafe(9)  # 12 URL-safe characters, ~72 bits


class Organization(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"

    class Plan(models.TextChoices):
        FREE = "FREE", "Free"
        BUSINESS = "BUSINESS", "Business"
        ENTERPRISE = "ENTERPRISE", "Enterprise"

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=60, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    plan = models.CharField(max_length=12, choices=Plan.choices, default=Plan.FREE)
    max_users = models.PositiveIntegerField(default=50, help_text="Seat limit for the plan (0 = unlimited).")

    # Branding (shown in the app header and emails).
    primary_color = models.CharField(max_length=7, default="#2563EB", validators=[hex_color])
    logo = models.TextField(blank=True, help_text="PNG/JPEG data URI, at most ~150 KB.")

    # Joining: an organisation-wide invite code, and/or automatic join for verified company domains.
    invite_code = models.CharField(max_length=32, unique=True, default=new_invite_code)
    allowed_email_domains = models.JSONField(default=list, blank=True)
    allow_domain_signup = models.BooleanField(default=False)

    # Security policy.
    require_mfa = models.BooleanField(default=False, help_text="Every member must turn on two-factor authentication.")
    default_clearance = models.CharField(max_length=20, default="INTERNAL")
    log_retention_days = models.PositiveIntegerField(default=365)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    @property
    def is_active(self) -> bool:
        return self.status == self.Status.ACTIVE

    def domain_allowed(self, email: str) -> bool:
        domain = (email or "").rsplit("@", 1)[-1].strip().lower()
        return bool(domain) and domain in {d.strip().lower() for d in (self.allowed_email_domains or [])}

    def seats_left(self) -> int | None:
        if not self.max_users:
            return None
        return max(self.max_users - self.members.filter(is_active=True).count(), 0)

    def __str__(self) -> str:
        return self.name


class Invitation(models.Model):
    """A personal, single-use, expiring invitation for one email address (optionally as an admin)."""

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.CharField(max_length=10, default="USER")
    token = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "email"], name="invite_org_email_idx")]

    @property
    def is_usable(self) -> bool:
        return self.accepted_at is None and self.revoked_at is None and self.expires_at > timezone.now()

    def __str__(self) -> str:
        return f"Invite {self.email} -> {self.organization}"
