"""Encryption at rest and attribute-based access control (department + clearance)."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from files import policy
from files.models import ProtectedFile
from files.tests import samples

URL = "/api/files/"


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    settings.PROTECTED_FILES_ROOT = tmp_path
    return tmp_path


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def upload(client, sensitivity="INTERNAL", department="", data=samples.PDF):
    return client.post(URL, {"file": SimpleUploadedFile("plan.pdf", data), "sensitivity": sensitivity,
                             "department": department}, format="multipart")


@pytest.fixture
def finance_user(django_user_model):
    return django_user_model.objects.create_user("fin", "fin@example.com", "S3cure!pass-2026", department="Finance")


@pytest.fixture
def finance_cleared(django_user_model):
    return django_user_model.objects.create_user("fin2", "fin2@example.com", "S3cure!pass-2026",
                                                 department="Finance", clearance="CONFIDENTIAL")


@pytest.mark.django_db
def test_files_are_stored_unencrypted_when_disabled(settings, user, storage):
    settings.ENCRYPT_FILES = False
    res = upload(client_for(user))
    f = ProtectedFile.objects.get(pk=res.json()["data"]["id"])
    assert f.encryption == "" and (storage / f.storage_path).read_bytes() == samples.PDF
    assert client_for(user).get(f"{URL}{f.pk}/download/").status_code == 200


@pytest.mark.django_db
def test_wrong_master_key_quarantines_instead_of_serving(settings, user):
    fid = upload(client_for(user)).json()["data"]["id"]
    from common.keys import _parse

    settings.FILE_ENCRYPTION_KEY = "A" * 43 + "="  # a different valid 32-byte key
    _parse.cache_clear()
    res = client_for(user).get(f"{URL}{fid}/download/")
    assert res.status_code == 403 and "integrity" in res.json()["message"]
    assert ProtectedFile.objects.get(pk=fid).security_status == "QUARANTINED"
    _parse.cache_clear()


@pytest.mark.django_db
def test_internal_file_with_department_is_hidden_from_other_departments(user, finance_user, other_user):
    other_user.department = "Marketing"
    other_user.save()
    fid = upload(client_for(finance_user), department="Finance").json()["data"]["id"]
    assert client_for(other_user).get(f"{URL}{fid}/").status_code == 403
    assert fid not in [f["id"] for f in client_for(other_user).get(URL).json()["data"]["results"]]
    colleague = type(finance_user).objects.create_user("fin3", "fin3@example.com", "S3cure!pass-2026", department="finance")
    assert client_for(colleague).get(f"{URL}{fid}/").status_code == 200  # department match is case-insensitive


@pytest.mark.django_db
def test_confidential_department_file_needs_clearance(user, finance_user, finance_cleared):
    fid = upload(client_for(user), sensitivity="CONFIDENTIAL", department="Finance").json()["data"]["id"]
    assert client_for(finance_user).get(f"{URL}{fid}/").status_code == 403       # right dept, INTERNAL clearance
    assert client_for(finance_cleared).get(f"{URL}{fid}/").status_code == 200    # right dept + CONFIDENTIAL
    listed = [f["id"] for f in client_for(finance_cleared).get(URL).json()["data"]["results"]]
    assert fid in listed


@pytest.mark.django_db
def test_confidential_without_department_stays_owner_and_admin_only(user, finance_cleared, admin_user):
    fid = upload(client_for(user), sensitivity="CONFIDENTIAL").json()["data"]["id"]
    assert client_for(finance_cleared).get(f"{URL}{fid}/").status_code == 403
    assert client_for(admin_user).get(f"{URL}{fid}/").status_code == 200


@pytest.mark.django_db
def test_highly_confidential_is_never_shared_by_attributes(user, finance_cleared):
    fid = upload(client_for(user), sensitivity="HIGHLY_CONFIDENTIAL", department="Finance").json()["data"]["id"]
    assert client_for(finance_cleared).get(f"{URL}{fid}/").status_code == 403


@pytest.mark.django_db
def test_public_clearance_user_sees_only_public_files(user, django_user_model):
    viewer = django_user_model.objects.create_user("guest", "guest@example.com", "S3cure!pass-2026", clearance="PUBLIC")
    internal = upload(client_for(user)).json()["data"]["id"]
    # different content: re-uploading the SAME bytes with a lower level is (correctly) blocked as a leak
    public = upload(client_for(user), sensitivity="PUBLIC", data=samples.PDF + b"%public").json()["data"]["id"]
    ids = [f["id"] for f in client_for(viewer).get(URL).json()["data"]["results"]]
    assert public in ids and internal not in ids


@pytest.mark.django_db
def test_denied_access_records_the_policy_reason(user, finance_user):
    from activity.models import ActivityLog

    fid = upload(client_for(user), sensitivity="CONFIDENTIAL", department="Finance").json()["data"]["id"]
    client_for(finance_user).get(f"{URL}{fid}/download/")
    log = ActivityLog.objects.filter(action="FILE_ACCESS", status_code=403).latest("timestamp")
    assert "clearance below CONFIDENTIAL" in log.metadata["policy_reason"]


@pytest.mark.django_db
def test_list_query_matches_single_object_policy(user, finance_user, finance_cleared, other_user):
    """visible_to (SQL) and can_view (Python) must agree for every user/file combination."""
    owner = client_for(user)
    for level in ("PUBLIC", "INTERNAL", "CONFIDENTIAL", "HIGHLY_CONFIDENTIAL"):
        for dept in ("", "Finance"):
            upload(owner, sensitivity=level, department=dept)
    files = list(ProtectedFile.objects.all())
    for viewer in (finance_user, finance_cleared, other_user):
        listed = set(policy.visible_to(viewer, ProtectedFile.objects.all()).values_list("pk", flat=True))
        assert listed == {f.pk for f in files if policy.can_view(viewer, f)}, viewer.username
