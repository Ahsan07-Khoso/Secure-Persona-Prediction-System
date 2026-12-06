"""Phase 12: alert listing, stats and the acknowledge -> resolve workflow."""
import pytest

from activity.models import ActivityLog
from alerts.models import Alert
from data_protection.models import SecurityEvent

URL = "/api/alerts/"


def make_alert(user, severity="HIGH", status="NEW", event=None, title="Many downloads"):
    return Alert.objects.create(user=user, alert_type="SUSPICIOUS_DOWNLOAD", title=title, message="12 downloads in 5 min",
                                severity=severity, status=status, security_event=event)


@pytest.fixture
def event(user):
    return SecurityEvent.objects.create(user=user, event_type="SUSPICIOUS_DOWNLOAD", severity="HIGH", description="x")


@pytest.mark.django_db
def test_users_see_only_alerts_about_themselves(user_client, user, other_user):
    mine = make_alert(user)
    theirs = make_alert(other_user)
    data = user_client.get(URL).json()["data"]
    assert [a["id"] for a in data["results"]] == [mine.pk]
    assert user_client.get(f"{URL}{theirs.pk}/").status_code == 404


@pytest.mark.django_db
def test_admin_sees_all_and_filters(admin_client, user, other_user):
    make_alert(user, "CRITICAL")
    make_alert(other_user, "LOW", status="RESOLVED")
    assert admin_client.get(URL).json()["data"]["count"] == 2
    assert admin_client.get(URL, {"severity": "CRITICAL"}).json()["data"]["count"] == 1
    assert admin_client.get(URL, {"status": "RESOLVED"}).json()["data"]["count"] == 1
    assert admin_client.get(URL, {"search": "sara"}).json()["data"]["count"] == 1


@pytest.mark.django_db
def test_stats_count_open_alerts_by_severity(user_client, admin_client, user, other_user):
    make_alert(user, "HIGH")
    make_alert(user, "HIGH", status="ACKNOWLEDGED")
    make_alert(user, "CRITICAL", status="RESOLVED")
    make_alert(other_user, "LOW")
    mine = user_client.get(f"{URL}stats/").json()["data"]
    assert mine["open_by_severity"] == {"LOW": 0, "MEDIUM": 0, "HIGH": 2, "CRITICAL": 0}
    assert mine["by_status"] == {"NEW": 1, "ACKNOWLEDGED": 1, "RESOLVED": 1}
    assert admin_client.get(f"{URL}stats/").json()["data"]["open_by_severity"]["LOW"] == 1


@pytest.mark.django_db
def test_only_admins_act_on_alerts(user_client, user):
    alert = make_alert(user)
    assert user_client.post(f"{URL}{alert.pk}/acknowledge/").status_code == 403
    assert user_client.post(f"{URL}{alert.pk}/resolve/", {"resolution_note": "x"}, format="json").status_code == 403
    alert.refresh_from_db()
    assert alert.status == "NEW"


@pytest.mark.django_db
def test_full_workflow_is_recorded_and_closes_the_event(admin_client, admin_user, user, event):
    alert = make_alert(user, event=event)
    res = admin_client.post(f"{URL}{alert.pk}/acknowledge/")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["status"] == "ACKNOWLEDGED" and data["acknowledged_by"]["username"] == "admin1"
    event.refresh_from_db()
    assert event.status == "INVESTIGATING"

    res = admin_client.post(f"{URL}{alert.pk}/resolve/", {"resolution_note": "Confirmed with the user: monthly report run."}, format="json")
    data = res.json()["data"]
    assert data["status"] == "RESOLVED" and data["resolved_by"]["username"] == "admin1"
    assert data["resolution_note"].startswith("Confirmed") and data["resolved_at"]
    event.refresh_from_db()
    assert event.status == "CLOSED"
    assert ActivityLog.objects.filter(action="ALERT_MANAGEMENT", user=admin_user).count() == 2


@pytest.mark.django_db
def test_resolve_requires_a_note(admin_client, user):
    alert = make_alert(user)
    res = admin_client.post(f"{URL}{alert.pk}/resolve/", {"resolution_note": "   "}, format="json")
    assert res.status_code == 400 and "resolution_note" in res.json()["errors"]


@pytest.mark.django_db
def test_direct_resolve_also_sets_acknowledgement(admin_client, user):
    alert = make_alert(user)
    data = admin_client.post(f"{URL}{alert.pk}/resolve/", {"resolution_note": "False positive"}, format="json").json()["data"]
    assert data["acknowledged_at"] is not None and data["acknowledged_by"]["username"] == "admin1"


@pytest.mark.django_db
def test_invalid_transitions_are_409(admin_client, user):
    alert = make_alert(user, status="RESOLVED")
    for path, body in [("acknowledge/", None), ("resolve/", {"resolution_note": "again"})]:
        res = admin_client.post(f"{URL}{alert.pk}/{path}", body, format="json")
        assert res.status_code == 409 and res.json()["error_code"] == "INVALID_STATE"
    acked = make_alert(user, status="ACKNOWLEDGED")
    assert admin_client.post(f"{URL}{acked.pk}/acknowledge/").status_code == 409


@pytest.mark.django_db
def test_event_stays_open_while_another_alert_is_open(admin_client, user, event):
    first = make_alert(user, event=event)
    make_alert(user, event=event, title="second")
    admin_client.post(f"{URL}{first.pk}/resolve/", {"resolution_note": "done"}, format="json")
    event.refresh_from_db()
    assert event.status != "CLOSED"


@pytest.mark.django_db
def test_alerts_cannot_be_created_edited_or_deleted_via_api(admin_client, user):
    alert = make_alert(user)
    assert admin_client.post(URL, {}, format="json").status_code == 405
    assert admin_client.patch(f"{URL}{alert.pk}/", {"status": "RESOLVED"}, format="json").status_code == 405
    assert admin_client.delete(f"{URL}{alert.pk}/").status_code == 405


@pytest.mark.django_db
def test_end_to_end_dlp_alert_can_be_resolved(api_client, admin_client, user):
    """A real detection (5 failed sign-ins) produces an alert that an admin then resolves."""
    for _ in range(5):
        api_client.post("/api/auth/login/", {"identifier": "ali", "password": "wrong"}, format="json")
    alert = Alert.objects.get()
    assert alert.severity == "HIGH" and alert.user == user
    res = admin_client.post(f"{URL}{alert.pk}/resolve/", {"resolution_note": "User forgot password; unlocked."}, format="json")
    assert res.status_code == 200 and SecurityEvent.objects.get().status == "CLOSED"
