"""Phase 11: protected file API — validation, policy, DLP events, integrity."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from activity.models import ActivityLog
from alerts.models import Alert
from data_protection.models import DetectionRule, SecurityEvent
from files.models import ProtectedFile
from files.tests import samples

URL = "/api/files/"


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    settings.PROTECTED_FILES_ROOT = tmp_path
    return tmp_path


def upload(client, name="report.pdf", data=samples.PDF, sensitivity="INTERNAL", description=""):
    return client.post(URL, {"file": SimpleUploadedFile(name, data), "sensitivity": sensitivity,
                             "description": description}, format="multipart")


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def other_client(other_user):
    return client_for(other_user)


# ---------------------------------------------------------------- upload
@pytest.mark.django_db
def test_upload_stores_privately_and_hides_internal_paths(user_client, user, storage):
    res = upload(user_client, sensitivity="CONFIDENTIAL", description="Q3 figures")
    assert res.status_code == 201, res.json()
    data = res.json()["data"]
    assert data["original_filename"] == "report.pdf" and data["sensitivity"] == "CONFIDENTIAL"
    assert data["owner"]["username"] == "ali" and data["can_download"] and data["can_delete"]
    assert "storage_path" not in data and "secure_filename" not in data
    f = ProtectedFile.objects.get()
    stored = storage / f.storage_path
    # Encrypted at rest: the bytes on disk are AES-256-GCM ciphertext, not the original PDF.
    on_disk = stored.read_bytes()
    assert on_disk.startswith(b"SPPENC1") and samples.PDF not in on_disk and "report" not in f.storage_path
    assert f.encryption == "AES-256-GCM" and f.wrapped_key and data["encrypted"] is True
    assert ActivityLog.objects.filter(action="FILE_UPLOAD", user=user, status_code=201).exists()
    # ...and the authorised download returns the original content.
    download = user_client.get(f"{URL}{f.pk}/download/")
    assert download.status_code == 200 and b"".join(download.streaming_content) == samples.PDF


@pytest.mark.django_db
def test_disguised_executable_is_rejected_and_raises_an_event(user_client, storage):
    res = upload(user_client, "invoice.pdf", samples.EXE)
    assert res.status_code == 415 and res.json()["error_code"] == "UNSUPPORTED_FILE_TYPE"
    assert not ProtectedFile.objects.exists() and not any(storage.rglob("*.*"))
    event = SecurityEvent.objects.get()
    assert event.event_type == "SUSPICIOUS_UPLOAD" and event.action_taken == "BLOCKED"


@pytest.mark.django_db
def test_oversized_upload_is_413_without_a_security_event(user_client, settings):
    settings.FILE_UPLOAD_MAX_BYTES = 10
    res = upload(user_client)
    assert res.status_code == 413 and res.json()["error_code"] == "FILE_TOO_LARGE"
    assert not SecurityEvent.objects.exists()


@pytest.mark.django_db
def test_copy_of_confidential_file_cannot_be_uploaded_as_public(user_client, other_client):
    upload(user_client, "salaries.xlsx", samples.XLSX, "HIGHLY_CONFIDENTIAL")
    res = upload(other_client, "harmless.xlsx", samples.XLSX, "PUBLIC")
    assert res.status_code == 403 and res.json()["error_code"] == "POLICY_BLOCKED"
    assert ProtectedFile.objects.count() == 1
    assert SecurityEvent.objects.get().event_type == "SUSPICIOUS_UPLOAD"
    assert upload(other_client, "harmless.xlsx", samples.XLSX, "HIGHLY_CONFIDENTIAL").status_code == 201


# ---------------------------------------------------------------- listing & viewing
@pytest.mark.django_db
def test_list_shows_own_and_open_files_only(user_client, other_client, admin_client):
    upload(user_client, "public.pdf", sensitivity="PUBLIC")
    upload(user_client, "internal.pdf", samples.PDF + b"1", "INTERNAL")
    upload(user_client, "secret.pdf", samples.PDF + b"2", "CONFIDENTIAL")
    upload(user_client, "topsecret.pdf", samples.PDF + b"3", "HIGHLY_CONFIDENTIAL")
    names = {f["original_filename"] for f in other_client.get(URL).json()["data"]["results"]}
    assert names == {"public.pdf", "internal.pdf"}  # others' confidential files aren't even listed
    assert user_client.get(URL).json()["data"]["count"] == 4
    assert admin_client.get(URL).json()["data"]["count"] == 4


@pytest.mark.django_db
def test_filters(user_client):
    upload(user_client, "a.pdf", sensitivity="PUBLIC")
    upload(user_client, "b.pdf", samples.PDF + b"x", "CONFIDENTIAL", description="board minutes")
    assert user_client.get(URL, {"sensitivity": "CONFIDENTIAL"}).json()["data"]["count"] == 1
    assert user_client.get(URL, {"search": "board"}).json()["data"]["count"] == 1


# ---------------------------------------------------------------- download policy + DLP
@pytest.mark.django_db
def test_owner_downloads_with_safe_headers(user_client, user):
    fid = upload(user_client).json()["data"]["id"]
    res = user_client.get(f"{URL}{fid}/download/")
    assert res.status_code == 200 and b"".join(res.streaming_content) == samples.PDF
    assert 'attachment; filename="report.pdf"' in res["Content-Disposition"]
    assert res["X-Content-Type-Options"] == "nosniff" and res["Cache-Control"] == "no-store"
    assert ActivityLog.objects.filter(action="FILE_DOWNLOAD", user=user).exists()


@pytest.mark.django_db
def test_anyone_signed_in_downloads_internal_files(user_client, other_client):
    fid = upload(user_client, sensitivity="INTERNAL").json()["data"]["id"]
    assert other_client.get(f"{URL}{fid}/download/").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("level,severity", [("CONFIDENTIAL", "HIGH"), ("HIGHLY_CONFIDENTIAL", "CRITICAL")])
def test_unauthorised_confidential_access_is_blocked_and_alerted(user_client, other_client, other_user, level, severity):
    fid = upload(user_client, sensitivity=level).json()["data"]["id"]
    for path in (f"{URL}{fid}/download/", f"{URL}{fid}/"):
        res = other_client.get(path)
        assert res.status_code == 403 and res.json()["error_code"] == "POLICY_BLOCKED"
    event = SecurityEvent.objects.get()  # the second attempt folds into the first (cooldown)
    assert (event.severity, event.action_taken, event.user, event.hit_count) == (severity, "BLOCKED", other_user, 2)
    assert Alert.objects.get().severity == severity
    assert not ActivityLog.objects.filter(action="UNAUTHORIZED_REQUEST").exists()  # not double-counted


@pytest.mark.django_db
def test_admin_download_of_highly_confidential_is_audited_not_alerted(user_client, admin_client):
    fid = upload(user_client, sensitivity="HIGHLY_CONFIDENTIAL").json()["data"]["id"]
    assert admin_client.get(f"{URL}{fid}/download/").status_code == 200
    event = SecurityEvent.objects.get()
    assert event.event_type == "SENSITIVE_FILE_ACCESS" and event.severity == "LOW" and not Alert.objects.exists()


@pytest.mark.django_db
def test_excessive_downloads_raise_an_alert(user_client):
    fid = upload(user_client).json()["data"]["id"]
    for _ in range(10):
        user_client.get(f"{URL}{fid}/download/")
    assert SecurityEvent.objects.get().event_type == "SUSPICIOUS_DOWNLOAD"


@pytest.mark.django_db
def test_downloads_pause_when_rule_is_set_to_block(user_client):
    DetectionRule.objects.filter(code="EXCESSIVE_DOWNLOADS").update(threshold=2, parameters={"block_during_window": True})
    fid = upload(user_client).json()["data"]["id"]
    user_client.get(f"{URL}{fid}/download/")
    user_client.get(f"{URL}{fid}/download/")  # threshold reached
    res = user_client.get(f"{URL}{fid}/download/")
    assert res.status_code == 403 and "paused" in res.json()["message"]


@pytest.mark.django_db
def test_tampered_file_is_quarantined_not_served(user_client, storage):
    fid = upload(user_client).json()["data"]["id"]
    f = ProtectedFile.objects.get(pk=fid)
    (storage / f.storage_path).write_bytes(b"%PDF-1.4 tampered")
    res = user_client.get(f"{URL}{fid}/download/")
    assert res.status_code == 403 and "integrity" in res.json()["message"]
    f.refresh_from_db()
    assert f.security_status == "QUARANTINED"
    assert user_client.get(f"{URL}{fid}/").json()["data"]["can_download"] is False


@pytest.mark.django_db
def test_tampered_storage_path_is_refused(user_client):
    fid = upload(user_client).json()["data"]["id"]
    ProtectedFile.objects.filter(pk=fid).update(storage_path="../../../etc/passwd")
    assert user_client.get(f"{URL}{fid}/download/").status_code == 403


# ---------------------------------------------------------------- edit & delete
@pytest.mark.django_db
def test_owner_may_raise_but_not_lower_sensitivity(user_client, admin_client):
    fid = upload(user_client, sensitivity="CONFIDENTIAL").json()["data"]["id"]
    assert user_client.patch(f"{URL}{fid}/", {"sensitivity": "PUBLIC"}, format="json").status_code == 403
    assert user_client.patch(f"{URL}{fid}/", {"sensitivity": "HIGHLY_CONFIDENTIAL"}, format="json").status_code == 200
    assert user_client.patch(f"{URL}{fid}/", {"description": "x"}, format="json").status_code == 403  # now admin-only
    assert admin_client.patch(f"{URL}{fid}/", {"sensitivity": "INTERNAL"}, format="json").status_code == 200


@pytest.mark.django_db
def test_other_users_cannot_edit_or_delete_open_files(user_client, other_client):
    fid = upload(user_client, sensitivity="PUBLIC").json()["data"]["id"]
    assert other_client.patch(f"{URL}{fid}/", {"description": "x"}, format="json").status_code == 403
    assert other_client.delete(f"{URL}{fid}/").status_code == 403


@pytest.mark.django_db
def test_highly_confidential_delete_is_admin_only_and_soft(user_client, admin_client):
    fid = upload(user_client, sensitivity="HIGHLY_CONFIDENTIAL").json()["data"]["id"]
    assert user_client.delete(f"{URL}{fid}/").status_code == 403
    assert admin_client.delete(f"{URL}{fid}/").status_code == 204
    assert user_client.get(URL).json()["data"]["count"] == 0
    assert user_client.get(f"{URL}{fid}/download/").status_code == 404
    kept = ProtectedFile.all_objects.get(pk=fid)
    assert kept.is_deleted and kept.deleted_by is not None  # retained for the audit trail
    assert ActivityLog.objects.filter(action="FILE_DELETE").exists()


@pytest.mark.django_db
def test_files_require_authentication(api_client):
    assert api_client.get(URL).status_code == 401
