"""Risk score and security report endpoints."""
import pytest
from rest_framework.test import APIClient

from activity.models import ActivityLog


@pytest.mark.django_db
def test_my_risk_and_admin_ranking(user, user_client, admin_client, admin_user):
    for _ in range(5):
        APIClient().post("/api/auth/login/", {"identifier": "ali", "password": "nope"}, format="json")
    mine = user_client.get("/api/security/risk/me/").json()["data"]
    assert mine["score"] > 0 and mine["factors"]
    ranking = admin_client.get("/api/security/risk/").json()["data"]
    assert ranking[0]["user"]["username"] == "ali" and ranking[0]["band"] in {"GUARDED", "ELEVATED", "HIGH"}
    assert user_client.get("/api/security/risk/").status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("fmt,content_type,magic", [("pdf", "application/pdf", b"%PDF-"), ("csv", "text/csv", b"\xef\xbb\xbf")])
def test_report_download_is_admin_only_and_audited(admin_client, user_client, fmt, content_type, magic):
    assert user_client.get(f"/api/security/report/?format={fmt}").status_code == 403
    res = admin_client.get(f"/api/security/report/?format={fmt}&days=7")
    assert res.status_code == 200 and res["Content-Type"].startswith(content_type)
    assert res.content.startswith(magic) and "attachment" in res["Content-Disposition"]
    assert ActivityLog.objects.filter(action="REPORT_EXPORT").exists()
