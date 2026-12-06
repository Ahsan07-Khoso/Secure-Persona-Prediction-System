"""Phase 9: activity monitoring API."""
import pytest

from activity.models import ActivityLog
from activity.services import record_activity


@pytest.fixture
def logs(user, other_user):
    record_activity("LOGIN", user=user, description="ali signed in")
    record_activity("FILE_DOWNLOAD", user=user, description="Downloaded report.pdf", severity="HIGH")
    record_activity("LOGIN", user=other_user, description="sara signed in")


@pytest.mark.django_db
def test_users_see_only_their_activity(user_client, logs):
    data = user_client.get("/api/activities/").json()["data"]
    assert data["count"] == 2 and {r["user"]["username"] for r in data["results"]} == {"ali"}


@pytest.mark.django_db
def test_admin_sees_all_and_filters(admin_client, logs):
    assert admin_client.get("/api/activities/").json()["data"]["count"] == 3
    assert admin_client.get("/api/activities/", {"action": "LOGIN"}).json()["data"]["count"] == 2
    assert admin_client.get("/api/activities/", {"severity": "HIGH"}).json()["data"]["count"] == 1
    assert admin_client.get("/api/activities/", {"search": "report"}).json()["data"]["count"] == 1


@pytest.mark.django_db
def test_other_users_entries_are_not_found(user_client, logs, other_user):
    theirs = ActivityLog.objects.get(user=other_user)
    assert user_client.get(f"/api/activities/{theirs.pk}/").status_code == 404


@pytest.mark.django_db
def test_audit_trail_cannot_be_modified_through_the_api(admin_client, logs):
    entry = ActivityLog.objects.first()
    assert admin_client.post("/api/activities/", {}, format="json").status_code == 405
    assert admin_client.patch(f"/api/activities/{entry.pk}/", {"description": "x"}, format="json").status_code == 405
    assert admin_client.delete(f"/api/activities/{entry.pk}/").status_code == 405


@pytest.mark.django_db
def test_metadata_is_not_exposed(admin_client, logs):
    assert "metadata" not in admin_client.get("/api/activities/").json()["data"]["results"][0]
