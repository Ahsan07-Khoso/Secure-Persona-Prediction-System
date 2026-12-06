"""Phase 13: dashboard scoping, zero-filled series, and query efficiency."""
from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from activity.models import ActivityLog
from activity.services import record_activity
from alerts.models import Alert
from conftest import HIGH_INPUT


@pytest.fixture
def data(user, other_user, user_client, active_model):
    user_client.post("/api/predictions/", HIGH_INPUT, format="json")
    record_activity("FILE_DOWNLOAD", user=user, description="x", severity="HIGH")
    record_activity("LOGIN", user=other_user, description="y")
    Alert.objects.create(user=user, alert_type="SUSPICIOUS_DOWNLOAD", title="a", message="m", severity="HIGH")
    Alert.objects.create(user=other_user, alert_type="DATA_EXPORT", title="b", message="m", severity="LOW", status="RESOLVED")


@pytest.mark.django_db
def test_user_summary_is_personal(user_client, data):
    s = user_client.get("/api/dashboard/summary/").json()["data"]
    assert s["scope"] == "personal" and s["total_users"] is None and s["active_users"] is None
    assert (s["total_predictions"], s["open_alerts"], s["suspicious_activities"]) == (1, 1, 1)


@pytest.mark.django_db
def test_admin_summary_is_system_wide(admin_client, data):
    s = admin_client.get("/api/dashboard/summary/").json()["data"]
    assert s["scope"] == "system" and s["total_users"] == 3 and s["active_users"] == 2
    assert s["open_alerts"] == 1  # the resolved one isn't open


@pytest.mark.django_db
def test_charts_are_zero_filled_and_scoped(user_client, admin_client, data):
    c = user_client.get("/api/dashboard/charts/", {"days": 7}).json()["data"]
    assert len(c["activity_trend"]) == 7 and len(c["prediction_trend"]) == 7
    assert c["activity_trend"][-1]["date"] == timezone.localdate().isoformat()
    assert sum(d["count"] for d in c["prediction_trend"]) == 1
    assert c["persona_distribution"] == [{"key": "high_spender", "label": "High Spender", "color": "#10b981", "count": 1}]
    assert [a["severity"] for a in c["alerts_by_severity"]] == ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    assert {a["action"] for a in c["activity_by_action"]} <= {"PREDICTION", "FILE_DOWNLOAD"}  # never sara's LOGIN
    a = admin_client.get("/api/dashboard/charts/", {"days": 7}).json()["data"]
    assert "LOGIN" in {x["action"] for x in a["activity_by_action"]}


@pytest.mark.django_db
def test_old_data_outside_the_period_is_excluded(user_client, user):
    ActivityLog.objects.bulk_create([ActivityLog(user=user, action="LOGIN", description="old",
                                                 timestamp=timezone.now() - timedelta(days=40))])
    c = user_client.get("/api/dashboard/charts/", {"days": 30}).json()["data"]
    assert sum(d["count"] for d in c["activity_trend"]) == 0


@pytest.mark.django_db
def test_bad_days_parameter_falls_back(user_client):
    assert len(user_client.get("/api/dashboard/charts/", {"days": "abc"}).json()["data"]["activity_trend"]) == 30
    assert len(user_client.get("/api/dashboard/charts/", {"days": 9999}).json()["data"]["activity_trend"]) == 365


@pytest.mark.django_db
def test_recent_lists_are_scoped(user_client, admin_client, data):
    mine = user_client.get("/api/dashboard/recent-alerts/").json()["data"]
    assert [a["title"] for a in mine] == ["a"]
    assert len(admin_client.get("/api/dashboard/recent-alerts/").json()["data"]) == 2
    users = {a["user"]["username"] for a in user_client.get("/api/dashboard/recent-activity/").json()["data"] if a["user"]}
    assert users == {"ali"}


@pytest.mark.django_db
def test_no_n_plus_one_in_recent_lists(admin_client, user):
    for i in range(20):
        record_activity("LOGIN", user=user, description=str(i))
    with CaptureQueriesContext(connection) as ctx:
        admin_client.get("/api/dashboard/recent-activity/")
    assert len(ctx.captured_queries) <= 3  # constant, not one query per row


@pytest.mark.django_db
def test_dashboard_requires_authentication(api_client):
    assert api_client.get("/api/dashboard/summary/").status_code == 401
