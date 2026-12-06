"""
Custom user model.

Created in Phase 2 on purpose: Django requires AUTH_USER_MODEL to be defined before the
first migration, and switching to a custom user later is very hard.
Passwords are stored only as PBKDF2 hashes by Django's auth framework.
"""
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from common.choices import Gender  # noqa: F401  (re-exported for convenience)


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Administrator"
    USER = "USER", "User"


class Clearance(models.TextChoices):
    """Attribute-based access: the highest file sensitivity a user may read in their department."""
    PUBLIC = "PUBLIC", "Public"
    INTERNAL = "INTERNAL", "Internal"
    CONFIDENTIAL = "CONFIDENTIAL", "Confidential"


class AppUserManager(UserManager):
    def create_user(self, username, email=None, password=None, **extra_fields):
        # Accounts created by trusted code (admins, management commands, demo data) are pre-verified.
        # Self-registration and unverified social sign-ins pass email_verified=False explicitly.
        extra_fields.setdefault("email_verified", True)
        return super().create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.ADMIN)
        extra_fields.setdefault("email_verified", True)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """
    `date_joined` (inherited) is the creation timestamp and is exposed as `created_at` by the API.
    `role` is the single source of truth for API authorization; `is_staff` is kept in sync
    only so admins can also use the Django admin site.
    """

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    age = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(13), MaxValueValidator(120)]
    )
    gender = models.CharField(max_length=20, choices=Gender.choices, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.USER, db_index=True)
    # The company this account belongs to (common/tenancy.py). Null only for platform operators
    # (superusers) and for single-company installs that never created an organisation.
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="members")
    locked_until = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Email verification (sign-up must be confirmed from the inbox before the first sign-in).
    email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)

    # Attribute-based access control attributes (files/policy.py).
    department = models.CharField(max_length=60, blank=True, db_index=True)
    clearance = models.CharField(max_length=20, choices=Clearance.choices, default=Clearance.INTERNAL)

    # Two-factor authentication (TOTP). The secret is stored AES-256-GCM encrypted (common/crypto.py).
    mfa_enabled = models.BooleanField(default=False)
    mfa_secret = models.CharField(max_length=255, blank=True)
    mfa_pending_secret = models.CharField(max_length=255, blank=True)  # set during setup, until confirmed
    mfa_last_step = models.BigIntegerField(null=True, blank=True)      # blocks re-use of a code
    mfa_recovery_codes = models.JSONField(default=list, blank=True)     # SHA-256 hashes, single use

    # Administrators receive security alert emails unless they switch them off.
    email_alerts = models.BooleanField(default=True)

    objects = AppUserManager()

    class Meta:
        ordering = ["-date_joined"]
        indexes = [models.Index(fields=["role", "is_active"]), models.Index(fields=["organization", "role"], name="user_org_role_idx")]

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        self.is_staff = self.role == Role.ADMIN or self.is_superuser
        super().save(*args, **kwargs)

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > timezone.now())

    def __str__(self) -> str:
        return self.username


class SocialAccount(models.Model):
    """A Google / Facebook / GitHub identity linked to a local account."""

    class Provider(models.TextChoices):
        GOOGLE = "google", "Google"
        FACEBOOK = "facebook", "Facebook"
        GITHUB = "github", "GitHub"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="social_accounts")
    provider = models.CharField(max_length=20, choices=Provider.choices)
    provider_uid = models.CharField(max_length=191)
    email = models.EmailField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["provider"]
        constraints = [models.UniqueConstraint(fields=["provider", "provider_uid"], name="uniq_social_identity")]

    def __str__(self) -> str:
        return f"{self.user} via {self.provider}"


class UserSession(models.Model):
    """
    One signed-in device/browser. The session id (`sid`) is stored inside the JWTs; revoking the
    session blacklists its refresh token and makes its access tokens fail immediately
    (accounts/authentication.py), instead of waiting for them to expire.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sessions")
    sid = models.CharField(max_length=32, unique=True)
    refresh_jti = models.CharField(max_length=255, blank=True)
    method = models.CharField(max_length=20, default="password")  # password, google, facebook, github
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-last_seen_at"]
        indexes = [models.Index(fields=["user", "revoked_at"], name="session_user_active_idx")]

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def __str__(self) -> str:
        return f"{self.user} session {self.sid[:8]}"
