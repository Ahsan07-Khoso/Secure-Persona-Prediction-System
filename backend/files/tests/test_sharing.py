"""Sending files to colleagues: policy checks, limits, revocation, audit and alerts."""
from datetime import timedelta

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from alerts.models import Alert
from conftest import PASSWORD
from data_protection.models import SecurityEvent
from files.models import FileShare
from files.tests import samples


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture(autouse=True)
def storage(settings, tmp_path):
    settings.PROTECTED_FILES_ROOT = tmp_path


@pytest.fixture
def team(django_user_model):
    make = django_user_model.objects.create_user
    return {
        "ayesha": make("ayesha", "ayesha@corp.test", PASSWORD, department="Sales", clearance="CONFIDENTIAL"),
        "sana": make("sana", "sana@corp.test", PASSWORD, department="Sales", clearance="CONFIDENTIAL"),
        "bilal": make("bilal", "bilal@corp.test", PASSWORD, department="Marketing", clearance="INTERNAL"),
        "boss": make("boss", "boss@corp.test", PASSWORD, role="ADMIN", clearance="CONFIDENTIAL"),
    }


def upload(user, name="notes.txt", data=b"Team notes\n", sensitivity="INTERNAL", department=""):
    res = client_for(user).post("/api/files/", {"file": SimpleUploadedFile(name, data), "sensitivity": sensitivity,
                                                "department": department}, format="multipart")
    assert res.status_code == 201, res.json()
    return res.json()["data"]


def share(user, file_id, recipients, **extra):
    return client_for(user).post(f"/api/files/{file_id}/share/", {"recipients": recipients, **extra}, format="json")


@pytest.mark.django_db
def test_share_inbox_download_and_email(team):
    f = upload(team["ayesha"])
    res = share(team["ayesha"], f["id"], [team["sana"].pk], message="For Monday")
    assert res.status_code == 201
    assert any("shared a file with you" in m.subject and m.to == ["sana@corp.test"] for m in mail.outbox)

    inbox = client_for(team["sana"]).get("/api/files/shares/").json()["data"]["results"]
    assert len(inbox) == 1 and inbox[0]["sender"]["username"] == "ayesha" and inbox[0]["status"] == "ACTIVE"
    download = client_for(team["sana"]).get(f"/api/files/shares/{inbox[0]['id']}/download/")
    assert download.status_code == 200 and b"".join(download.streaming_content) == b"Team notes\n"
    s = FileShare.objects.get()
    assert s.download_count == 1 and s.first_opened_at is not None
    sent = client_for(team["ayesha"]).get("/api/files/shares/?box=sent").json()["data"]["results"]
    assert sent[0]["download_count"] == 1  # the sender sees that it was opened
    # only the recipient can use the share
    assert client_for(team["bilal"]).get(f"/api/files/shares/{s.pk}/download/").status_code == 404


@pytest.mark.django_db
def test_confidential_file_to_another_department_is_blocked_and_alerted(team):
    f = upload(team["ayesha"], "q3.pdf", samples.PDF, "CONFIDENTIAL", "Sales")
    res = share(team["ayesha"], f["id"], [team["sana"].pk, team["bilal"].pk])
    assert res.status_code == 403 and res.json()["error_code"] == "POLICY_BLOCKED"
    assert "bilal" in res.json()["message"]
    assert FileShare.objects.count() == 0  # all-or-nothing: sana doesn't get it either
    event = SecurityEvent.objects.get(event_type="DATA_LEAK_ATTEMPT")
    assert event.action_taken == "BLOCKED" and event.user == team["ayesha"]
    assert Alert.objects.filter(security_event=event).exists()
    # within the department it's fine
    assert share(team["ayesha"], f["id"], [team["sana"].pk]).status_code == 201


@pytest.mark.django_db
def test_highly_confidential_only_shared_by_admins(team):
    f = upload(team["boss"], "payroll.xlsx", samples.XLSX, "HIGHLY_CONFIDENTIAL")
    assert share(team["boss"], f["id"], [team["sana"].pk]).status_code == 201
    assert share(team["boss"], f["id"], [team["bilal"].pk]).status_code == 403  # clearance too low


@pytest.mark.django_db
def test_users_can_only_share_their_own_files(team):
    f = upload(team["ayesha"], sensitivity="PUBLIC")
    assert share(team["bilal"], f["id"], [team["sana"].pk]).status_code == 403


@pytest.mark.django_db
def test_download_limit_expiry_and_revocation(team):
    f = upload(team["ayesha"])
    sid = share(team["ayesha"], f["id"], [team["sana"].pk], max_downloads=1).json()["data"][0]["id"]
    sana = client_for(team["sana"])
    assert sana.get(f"/api/files/shares/{sid}/download/").status_code == 200
    second = sana.get(f"/api/files/shares/{sid}/download/")
    assert second.status_code == 403 and "all the downloads" in second.json()["message"]

    sid2 = share(team["ayesha"], f["id"], [team["sana"].pk]).json()["data"][0]["id"]
    FileShare.objects.filter(pk=sid2).update(expires_at=timezone.now() - timedelta(minutes=1))
    assert "expired" in sana.get(f"/api/files/shares/{sid2}/download/").json()["message"]

    sid3 = share(team["ayesha"], f["id"], [team["sana"].pk]).json()["data"][0]["id"]
    assert client_for(team["bilal"]).post(f"/api/files/shares/{sid3}/revoke/").status_code == 404
    assert client_for(team["ayesha"]).post(f"/api/files/shares/{sid3}/revoke/").status_code == 200
    assert "withdrawn" in sana.get(f"/api/files/shares/{sid3}/download/").json()["message"]


@pytest.mark.django_db
def test_policy_is_rechecked_at_download(team):
    f = upload(team["ayesha"], "q3.pdf", samples.PDF, "CONFIDENTIAL", "Sales")
    sid = share(team["ayesha"], f["id"], [team["sana"].pk]).json()["data"][0]["id"]
    team["sana"].department = "Marketing"  # moved team after receiving it
    team["sana"].save()
    res = client_for(team["sana"]).get(f"/api/files/shares/{sid}/download/")
    assert res.status_code == 403 and "no longer allowed" in res.json()["message"]


@pytest.mark.django_db
def test_excessive_sharing_raises_an_alert(team):
    from data_protection.models import DetectionRule

    DetectionRule.objects.filter(code="EXCESSIVE_SHARING").update(threshold=3)
    f = upload(team["ayesha"])
    for _ in range(3):
        share(team["ayesha"], f["id"], [team["sana"].pk])
    assert SecurityEvent.objects.filter(event_type="EXCESSIVE_SHARING", user=team["ayesha"]).exists()


@pytest.mark.django_db
def test_colleague_search_lists_only_active_people_in_my_organisation(team, django_user_model):
    from organizations.models import Organization

    outsider_org = Organization.objects.create(name="Other", slug="other")
    django_user_model.objects.create_user("outsider", "o@other.test", PASSWORD, organization=outsider_org)
    names = {p["username"] for p in client_for(team["ayesha"]).get("/api/files/colleagues/").json()["data"]}
    assert names == {"sana", "bilal", "boss"}
