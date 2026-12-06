"""Protected-file operations. Every outcome is audited and passed to the DLP engine."""
from __future__ import annotations

import hashlib
import io

from django.conf import settings
from django.db import transaction
from django.http import FileResponse
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from activity.services import record_activity
from common import crypto
from common.choices import ActivityAction, ActivitySeverity, FileSecurityStatus, Sensitivity
from common.exceptions import FileTooLarge, PolicyBlocked, UnsupportedFileType
from common.keys import master_key
from common.permissions import is_admin
from common.tenancy import tenant_filter
from data_protection import engine

from . import policy
from .models import ProtectedFile
from .storage import StorageError, read_decrypted, remove, resolve_inside, save_stream, sha256_of
from .validators import UploadRejected, sanitize_filename, validate_upload


def _root():
    return settings.PROTECTED_FILES_ROOT


# ----------------------------------------------------------------------------- upload
def upload_file(request, uploaded, sensitivity: str, description: str, *, department: str = "") -> ProtectedFile:
    try:
        v = validate_upload(uploaded.name, uploaded.size, uploaded,
                            allowed_extensions=settings.ALLOWED_UPLOAD_EXTENSIONS, max_bytes=settings.FILE_UPLOAD_MAX_BYTES)
    except UploadRejected as exc:
        log = record_activity(ActivityAction.FILE_UPLOAD, request=request, status_code=413 if exc.kind == "size" else 415,
                              severity=ActivitySeverity.LOW if exc.kind == "size" else ActivitySeverity.MEDIUM,
                              description=f"Upload rejected: {exc.message}"[:255],
                              metadata={"filename": sanitize_filename(uploaded.name), "reason": exc.message})
        if exc.kind == "size":
            raise FileTooLarge(exc.message) from None
        engine.on_upload(request, rejected_reason=exc.message, activity=log)  # disguised/blocked content is suspicious
        raise UnsupportedFileType(exc.message) from None

    # Fingerprint before storing, to stop a confidential file being re-uploaded as a less sensitive copy.
    digest = hashlib.sha256()
    for chunk in uploaded.chunks():
        digest.update(chunk)
    sha = digest.hexdigest()
    stricter = [lvl for lvl, rank in policy.RANK.items() if rank > policy.RANK[sensitivity]]
    same_org = tenant_filter(ProtectedFile.objects.all(), request.user)
    if not is_admin(request.user) and same_org.filter(sha256=sha, sensitivity__in=stricter).exists():
        reason = (f"'{v.display_name}' is a copy of a file already classified above "
                  f"{Sensitivity(sensitivity).label.lower()}; uploading it with lower sensitivity was blocked.")
        log = record_activity(ActivityAction.FILE_UPLOAD, request=request, status_code=403, severity=ActivitySeverity.HIGH,
                              description=f"Upload blocked: copy of a more sensitive file ({v.display_name})"[:255],
                              metadata={"filename": v.display_name, "sha256": sha, "requested_sensitivity": sensitivity})
        engine.on_upload(request, rejected_reason=reason, activity=log)
        raise PolicyBlocked("This file already exists with a higher sensitivity level. Upload it with at least that level.")

    uploaded.seek(0)
    # Encryption at rest: a fresh AES-256 data key per file, stored wrapped with the master key.
    data_key = crypto.new_data_key() if settings.ENCRYPT_FILES else None
    relative, secure_name, stored_sha, size = save_stream(_root(), uploaded.chunks(), v.extension, data_key=data_key)
    try:
        with transaction.atomic():
            f = ProtectedFile.objects.create(
                owner=request.user, organization_id=request.user.organization_id, original_filename=v.display_name, secure_filename=secure_name, mime_type=v.mime_type,
                extension=v.extension, size_bytes=size, sha256=stored_sha, sensitivity=sensitivity,
                security_status=FileSecurityStatus.CLEAN, storage_path=relative, description=description.strip()[:500],
                department=(department or "").strip()[:60],
                encryption=crypto.ALGORITHM if data_key else "",
                wrapped_key=crypto.wrap_key(master_key(), data_key, context=secure_name) if data_key else "",
            )
    except Exception:
        remove(_root(), relative)  # never leave orphaned bytes on disk
        raise
    log = record_activity(ActivityAction.FILE_UPLOAD, request=request, status_code=201,
                          description=f"Uploaded '{f.original_filename}' ({f.get_sensitivity_display()})"[:255],
                          metadata={"file_id": f.pk, "sensitivity": f.sensitivity, "size": size,
                                    "encrypted": bool(data_key), "department": f.department})
    engine.on_upload(request, activity=log)  # upload-volume rule
    return f


# ----------------------------------------------------------------------------- access
def deny_access(request, f: ProtectedFile, operation: str):
    """Record the denied attempt (with the policy's reason), raise the DLP event, and block the request."""
    _allowed, reason = policy.attribute_decision(request.user, f)
    log = record_activity(ActivityAction.FILE_ACCESS, request=request, status_code=403, severity=ActivitySeverity.HIGH,
                          description=f"Denied {operation} of '{f.original_filename}' ({f.get_sensitivity_display()}): {reason}"[:255],
                          metadata={"file_id": f.pk, "operation": operation, "sensitivity": f.sensitivity,
                                    "department": f.department, "policy_reason": reason})
    engine.on_denied_file_access(request, file=f, activity=log)
    raise PolicyBlocked("You don't have access to this file. The attempt has been recorded.")


def ensure_viewable(request, f: ProtectedFile, operation: str = "view") -> None:
    if not policy.can_view(request.user, f):
        deny_access(request, f, operation)


def download_file(request, f: ProtectedFile) -> FileResponse:
    ensure_viewable(request, f, "download")
    return _deliver(request, f)


def _deliver(request, f: ProtectedFile, *, share=None) -> FileResponse:
    """Integrity-check, decrypt, audit and stream a file the caller has already authorised."""
    if f.security_status == FileSecurityStatus.QUARANTINED:
        raise PolicyBlocked("This file is quarantined and can't be downloaded.")
    if not is_admin(request.user) and engine.download_blocked(request.user):
        raise PolicyBlocked("Downloads are paused for your account after unusually many downloads. An administrator has been alerted.")

    try:
        path = resolve_inside(_root(), f.storage_path)
    except StorageError:
        _quarantine(request, f, "stored path points outside protected storage")
        raise PolicyBlocked("This file failed a security check and has been quarantined.") from None
    if not path.exists():
        _quarantine(request, f, "file content is missing from storage")
        raise NotFound("The file content is missing. It has been quarantined for an administrator to review.")

    content = None
    if f.encryption:
        # Decrypt with this file's own key; AES-GCM authentication + the SHA-256 both prove integrity.
        try:
            data_key = crypto.unwrap_key(master_key(), f.wrapped_key, context=f.secure_filename)
            content, digest = read_decrypted(_root(), f.storage_path, data_key=data_key, context=f.secure_filename,
                                             max_bytes=max(settings.FILE_UPLOAD_MAX_BYTES, f.size_bytes))
        except crypto.CryptoError:
            _quarantine(request, f, "encrypted content failed authentication (tampered or wrong key)")
            raise PolicyBlocked("This file failed its integrity check and has been quarantined.") from None
    else:
        digest = sha256_of(path)
    if digest != f.sha256:
        _quarantine(request, f, "file content changed on disk (checksum mismatch)")
        raise PolicyBlocked("This file failed its integrity check and has been quarantined.")

    via = f" shared by {share.sender.username}" if share is not None else ""
    log = record_activity(ActivityAction.FILE_DOWNLOAD, request=request, status_code=200,
                          description=f"Downloaded '{f.original_filename}' ({f.get_sensitivity_display()}){via}"[:255],
                          metadata={"file_id": f.pk, "sensitivity": f.sensitivity,
                                    **({"share_id": share.pk} if share is not None else {})})
    engine.on_download(request, file=f, activity=log)
    stream = io.BytesIO(content) if content is not None else open(path, "rb")
    response = FileResponse(stream, as_attachment=True, filename=f.original_filename, content_type=f.mime_type)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "no-store"
    return response


def _quarantine(request, f: ProtectedFile, reason: str) -> None:
    ProtectedFile.all_objects.filter(pk=f.pk).update(security_status=FileSecurityStatus.QUARANTINED)
    record_activity(ActivityAction.FILE_ACCESS, request=request, status_code=409, severity=ActivitySeverity.HIGH,
                    description=f"'{f.original_filename}' quarantined: {reason}"[:255],
                    metadata={"file_id": f.pk, "reason": reason})


# ----------------------------------------------------------------------------- manage
def delete_file(request, f: ProtectedFile) -> None:
    ensure_viewable(request, f, "delete")
    if not policy.can_delete(request.user, f):
        raise PermissionDenied("Only administrators can delete highly confidential files."
                               if f.sensitivity == Sensitivity.HIGHLY_CONFIDENTIAL else "You can only delete your own files.")
    # Soft delete: the row and bytes are kept for the audit trail; the file disappears from the app.
    ProtectedFile.all_objects.filter(pk=f.pk).update(is_deleted=True, deleted_at=timezone.now(), deleted_by=request.user)
    record_activity(ActivityAction.FILE_DELETE, request=request, status_code=204,
                    description=f"Deleted '{f.original_filename}' ({f.get_sensitivity_display()})"[:255],
                    metadata={"file_id": f.pk})


def update_file(request, f: ProtectedFile, data: dict) -> ProtectedFile:
    ensure_viewable(request, f, "edit")
    if not policy.can_modify(request.user, f):
        raise PermissionDenied("Only administrators can change highly confidential files."
                               if f.sensitivity == Sensitivity.HIGHLY_CONFIDENTIAL else "You can only change your own files.")
    new_level = data.get("sensitivity", f.sensitivity)
    if not policy.can_change_sensitivity(request.user, f, new_level):
        raise PermissionDenied("Only administrators can lower the sensitivity of a confidential file.")
    before = {"sensitivity": f.sensitivity, "description": f.description, "department": f.department}
    f.sensitivity = new_level
    f.description = data.get("description", f.description).strip()[:500]
    f.department = data.get("department", f.department).strip()[:60]
    f.save(update_fields=["sensitivity", "description", "department", "updated_at"])
    access_changed = before["sensitivity"] != f.sensitivity or before["department"] != f.department
    record_activity(ActivityAction.FILE_ACCESS, request=request, status_code=200,
                    severity=ActivitySeverity.MEDIUM if access_changed else ActivitySeverity.INFO,
                    description=(f"Updated '{f.original_filename}': sensitivity {before['sensitivity']} -> {f.sensitivity}, "
                                 f"department '{before['department']}' -> '{f.department}'")[:255],
                    metadata={"file_id": f.pk, "before": before,
                              "after": {"sensitivity": f.sensitivity, "department": f.department}})
    return f


# ----------------------------------------------------------------------------- generated files
def store_generated_file(request, *, filename: str, content: bytes, sensitivity: str, description: str = "",
                         mime_type: str = "text/plain") -> ProtectedFile:
    """Save content the system generated (e.g. a recommendations report) as an encrypted protected file."""
    extension = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".txt"
    if extension not in settings.ALLOWED_UPLOAD_EXTENSIONS:
        raise UnsupportedFileType("This file type can't be stored.")
    data_key = crypto.new_data_key() if settings.ENCRYPT_FILES else None
    relative, secure_name, sha, size = save_stream(_root(), [content], extension, data_key=data_key)
    try:
        f = ProtectedFile.objects.create(
            owner=request.user, organization_id=request.user.organization_id, original_filename=sanitize_filename(filename),
            secure_filename=secure_name, mime_type=mime_type, extension=extension, size_bytes=size, sha256=sha,
            sensitivity=sensitivity, security_status=FileSecurityStatus.CLEAN, storage_path=relative,
            description=description[:500], encryption=crypto.ALGORITHM if data_key else "",
            wrapped_key=crypto.wrap_key(master_key(), data_key, context=secure_name) if data_key else "",
        )
    except Exception:
        remove(_root(), relative)
        raise
    record_activity(ActivityAction.FILE_UPLOAD, request=request, status_code=201,
                    description=f"Saved generated file '{f.original_filename}' ({f.get_sensitivity_display()})"[:255],
                    metadata={"file_id": f.pk, "sensitivity": f.sensitivity, "size": size, "generated": True})
    return f


# ----------------------------------------------------------------------------- sharing
def share_file(request, f: ProtectedFile, *, recipients: list, message: str = "", expires_in_days: int | None = None,
               max_downloads: int | None = None) -> list:
    """
    Send a file to colleagues. The whole request is refused if ANY recipient fails the policy, so a
    leak can't slip through inside a batch; each refusal is a blocked DLP event and alert.
    """
    from datetime import timedelta

    from notifications.services import send_file_shared_email

    from .models import FileShare

    ensure_viewable(request, f, "share")
    if f.security_status == FileSecurityStatus.QUARANTINED:
        raise PolicyBlocked("This file is quarantined and can't be shared.")
    if not policy.can_share(request.user, f):
        raise PermissionDenied("Only administrators can share highly confidential files."
                               if f.sensitivity == Sensitivity.HIGHLY_CONFIDENTIAL else "You can only share your own files.")

    refused = []
    for recipient in recipients:
        allowed, reason = policy.share_decision(request.user, recipient, f)
        if not allowed:
            refused.append((recipient, reason))
    if refused:
        for recipient, reason in refused:
            log = record_activity(ActivityAction.FILE_SHARE, request=request, status_code=403, severity=ActivitySeverity.HIGH,
                                  description=f"Blocked sharing '{f.original_filename}' with {recipient.username}: {reason}"[:255],
                                  metadata={"file_id": f.pk, "recipient_id": recipient.pk, "reason": reason, "blocked": True})
            engine.on_share_blocked(request, file=f, recipient=recipient, reason=reason, activity=log)
        details = "; ".join(f"{r.username}: {why}" for r, why in refused)
        raise PolicyBlocked(f"Sharing was blocked by the data protection policy ({details}). The attempt has been recorded.")

    expires_at = timezone.now() + timedelta(days=expires_in_days) if expires_in_days else None
    shares = []
    with transaction.atomic():
        for recipient in recipients:
            share = FileShare.objects.create(file=f, organization_id=f.organization_id, sender=request.user,
                                             recipient=recipient, message=message.strip()[:500], expires_at=expires_at,
                                             max_downloads=max_downloads)
            shares.append(share)
    last = None
    for share in shares:
        last = record_activity(ActivityAction.FILE_SHARE, request=request, status_code=201,
                               description=f"Shared '{f.original_filename}' ({f.get_sensitivity_display()}) "
                                           f"with {share.recipient.username}"[:255],
                               metadata={"file_id": f.pk, "share_id": share.pk, "recipient_id": share.recipient_id,
                                         "expires_at": expires_at.isoformat() if expires_at else None,
                                         "max_downloads": max_downloads})
        send_file_shared_email(share)
    engine.on_share(request, shares=len(shares), activity=last)
    return shares


def revoke_share(request, share) -> None:
    if share.revoked_at is not None:
        return
    share.revoked_at = timezone.now()
    share.revoked_by = request.user
    share.save(update_fields=["revoked_at", "revoked_by"])
    record_activity(ActivityAction.FILE_SHARE_REVOKE, request=request, status_code=200,
                    description=f"Revoked access of {share.recipient.username} to '{share.file.original_filename}'"[:255],
                    metadata={"share_id": share.pk, "file_id": share.file_id, "recipient_id": share.recipient_id})


def download_shared(request, share) -> FileResponse:
    """A recipient opens a file shared with them. Limits and the policy are re-checked every time."""
    from .models import FileShare

    f = share.file
    if share.recipient_id != request.user.pk:
        raise NotFound()
    state = share.status
    if state != "ACTIVE":
        messages = {"REVOKED": "The sender has withdrawn access to this file.", "EXPIRED": "Access to this file has expired.",
                    "USED_UP": "You have used all the downloads allowed for this file.",
                    "FILE_DELETED": "This file has been deleted."}
        raise PolicyBlocked(messages.get(state, "This share is no longer available."))
    allowed, reason = policy.share_decision(share.sender, request.user, f)
    if not allowed:
        log = record_activity(ActivityAction.FILE_ACCESS, request=request, status_code=403, severity=ActivitySeverity.HIGH,
                              description=f"Denied shared download of '{f.original_filename}': {reason}"[:255],
                              metadata={"file_id": f.pk, "share_id": share.pk, "policy_reason": reason})
        engine.on_denied_file_access(request, file=f, activity=log)
        raise PolicyBlocked("Your access to this file is no longer allowed by the policy. The attempt has been recorded.")
    response = _deliver(request, f, share=share)  # also enforces quarantine and the download-pause rule
    now = timezone.now()
    FileShare.objects.filter(pk=share.pk).update(download_count=share.download_count + 1, last_downloaded_at=now,
                                                 first_opened_at=share.first_opened_at or now)
    return response
