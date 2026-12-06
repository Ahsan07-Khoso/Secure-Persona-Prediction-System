"""Phase 9-10: security APIs are admin-only; behaviour endpoints."""
import pytest

from activity.models import ActivityLog
from data_protection.models import DetectionRule, SecurityEvent


@pytest.fixture
def event(user):
    return SecurityEvent.objects.create(user=user, event_type="SUSPICIOUS_DOWNLOAD", severity="HIGH", description="12 downloads")


@pytest.mark.django_db
def test_security_endpoints_are_admin_only(user_client, event):
    assert user_client.get("/api/security/events/").status_code == 403
    assert user_client.get("/api/security/rules/").status_code == 403
    rule = DetectionRule.objects.first()
    assert user_client.patch(f"/api/security/rules/{rule.pk}/", {"threshold": 1000}, format="json").status_code == 403


@pytest.mark.django_db
def test_admin_lists_and_filters_events(admin_client, event):
    data = admin_client.get("/api/security/events/", {"severity": "HIGH"}).json()["data"]
    assert data["count"] == 1 and data["results"][0]["user"]["username"] == "ali"
    assert admin_client.get("/api/security/events/", {"event_type": "TOKEN_ABUSE"}).json()["data"]["count"] == 0


@pytest.mark.django_db
def test_admin_changes_event_status_and_it_is_audited(admin_client, event):
    res = admin_client.patch(f"/api/security/events/{event.pk}/", {"status": "INVESTIGATING"}, format="json")
    assert res.status_code == 200 and res.json()["data"]["status"] == "INVESTIGATING"
    assert ActivityLog.objects.filter(action="USER_MANAGEMENT", description__contains=f"#{event.pk}").exists()
    assert admin_client.patch(f"/api/security/events/{event.pk}/", {"status": "DONE"}, format="json").status_code == 400


@pytest.mark.django_db
def test_rules_list_is_complete_and_validated(admin_client):
    rules = admin_client.get("/api/security/rules/").json()["data"]
    assert len(rules) == 12  # 10 original rules + 2 file-sharing rules
    rule = DetectionRule.objects.get(code="EXCESSIVE_DOWNLOADS")
    assert admin_client.patch(f"/api/security/rules/{rule.pk}/", {"threshold": 0}, format="json").status_code == 400
    assert admin_client.patch(f"/api/security/rules/{rule.pk}/", {"code": "X", "threshold": 20}, format="json").status_code == 200
    rule.refresh_from_db()
    assert rule.code == "EXCESSIVE_DOWNLOADS" and rule.threshold == 20 and rule.updated_by is not None


@pytest.mark.django_db
def test_behavior_endpoints(user_client, admin_client, user, other_user):
    assert user_client.get("/api/security/behavior/me/").json()["data"]["user"]["username"] == "ali"
    assert user_client.get(f"/api/security/behavior/{other_user.pk}/").status_code == 403
    data = admin_client.get(f"/api/security/behavior/{user.pk}/").json()["data"]
    assert "indicators" in data and data["anomaly_score"] is None
