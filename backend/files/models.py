"""
Metadata for protected files. File bytes live under settings.PROTECTED_FILES_ROOT, outside
any publicly served directory, under a random name; the original name is display-only.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from common.choices import FileSecurityStatus, Sensitivity


class ActiveFileManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class ProtectedFile(models.Model):
    # PROTECT: users who own files are deactivated rather than deleted, keeping ownership auditable.
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="protected_files")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    original_filename = models.CharField(max_length=255)
    secure_filename = models.CharField(max_length=64, unique=True)  # uuid4 hex + extension
    mime_type = models.CharField(max_length=100)
    extension = models.CharField(max_length=10)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    sensitivity = models.CharField(max_length=20, choices=Sensitivity.choices, default=Sensitivity.INTERNAL)
    security_status = models.CharField(max_length=15, choices=FileSecurityStatus.choices, default=FileSecurityStatus.CLEAN)
    # Relative to PROTECTED_FILES_ROOT. Internal only: never serialised to the API.
    storage_path = models.CharField(max_length=255)
    description = models.CharField(max_length=500, blank=True)
    # Attribute-based access: a department restricts the file to that department (files/policy.py).
    department = models.CharField(max_length=60, blank=True, db_index=True)
    # Encryption at rest. `wrapped_key` is this file's AES-256 data key, itself encrypted with the
    # master key from FILE_ENCRYPTION_KEY. Empty `encryption` = stored before encryption was enabled.
    encryption = models.CharField(max_length=20, blank=True)
    wrapped_key = models.CharField(max_length=200, blank=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    uploaded_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActiveFileManager()      # hides soft-deleted files everywhere by default
    all_objects = models.Manager()     # includes deleted files (audit, admin)

    class Meta:
        ordering = ["-uploaded_at"]
        base_manager_name = "all_objects"
        indexes = [
            models.Index(fields=["owner", "uploaded_at"], name="file_owner_time_idx"),
            models.Index(fields=["sensitivity"], name="file_sensitivity_idx"),
            models.Index(fields=["sha256"], name="file_sha256_idx"),
            models.Index(fields=["is_deleted", "uploaded_at"], name="file_deleted_time_idx"),
            models.Index(fields=["organization", "uploaded_at"], name="file_org_time_idx"),
        ]

    def __str__(self) -> str:
        return self.original_filename


class FileShare(models.Model):
    """
    One file sent by one user to another (NevonProjects: "the user can send the file to other users;
    recipients can view the received data"). Each share is checked by the data protection policy when
    it is sent and again at every download, can expire or be limited to N downloads, can be revoked,
    and every use is audited.
    """

    file = models.ForeignKey(ProtectedFile, on_delete=models.CASCADE, related_name="shares")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="files_shared")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="files_received")
    message = models.CharField(max_length=500, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    max_downloads = models.PositiveIntegerField(null=True, blank=True)
    download_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    first_opened_at = models.DateTimeField(null=True, blank=True)
    last_downloaded_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "created_at"], name="share_recipient_time_idx"),
            models.Index(fields=["sender", "created_at"], name="share_sender_time_idx"),
            models.Index(fields=["organization", "created_at"], name="share_org_time_idx"),
        ]

    @property
    def status(self) -> str:
        if self.revoked_at:
            return "REVOKED"
        if self.file.is_deleted:
            return "FILE_DELETED"
        if self.expires_at and self.expires_at <= timezone.now():
            return "EXPIRED"
        if self.max_downloads is not None and self.download_count >= self.max_downloads:
            return "USED_UP"
        return "ACTIVE"

    def __str__(self) -> str:
        return f"{self.file} -> {self.recipient}"
