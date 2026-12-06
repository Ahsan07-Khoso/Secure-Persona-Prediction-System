"""Phase 7-8: prediction API."""
import pytest

from activity.models import ActivityLog
from common.csv_export import safe_cell
from conftest import HIGH_INPUT
from personas.models import PersonaProfile
from predictions.models import Prediction

URL = "/api/predictions/"


@pytest.mark.django_db
def test_prediction_returns_persona_certainty_and_recommendations(user_client, user, active_model):
    res = user_client.post(URL, HIGH_INPUT, format="json")
    assert res.status_code == 201, res.json()
    data = res.json()["data"]
    assert data["persona"] == {"key": "high_spender", "label": "High Spender", "color": "#10b981"}
    assert data["cluster_id"] == 2 and data["confidence"] == 1.0  # input sits exactly on the centroid
    assert data["model_version"] == "v1-test"
    assert data["input"]["gender"] == "FEMALE"
    assert len(data["recommendations"]) >= 1 and data["recommendations"][0]["persona_key"] == "high_spender"
    assert PersonaProfile.objects.get(user=user).current_prediction_id == data["id"]
    log = ActivityLog.objects.get(action="PREDICTION")
    assert log.user == user and log.metadata["persona"] == "high_spender"


@pytest.mark.django_db
def test_gender_does_not_change_the_persona(user_client, active_model):
    a = user_client.post(URL, {**HIGH_INPUT, "gender": "MALE"}, format="json").json()["data"]
    b = user_client.post(URL, {**HIGH_INPUT, "gender": "FEMALE"}, format="json").json()["data"]
    assert (a["cluster_id"], a["confidence"]) == (b["cluster_id"], b["confidence"])


@pytest.mark.django_db
@pytest.mark.parametrize("field,value", [("age", 15), ("spending_score", 150), ("income", 0), ("gender", "X")])
def test_invalid_input_is_rejected(user_client, active_model, field, value):
    res = user_client.post(URL, {**HIGH_INPUT, field: value}, format="json")
    assert res.status_code == 400 and field in res.json()["errors"]
    assert Prediction.objects.count() == 0


@pytest.mark.django_db
def test_no_active_model_returns_503(user_client):
    res = user_client.post(URL, HIGH_INPUT, format="json")
    assert res.status_code == 503 and res.json()["error_code"] == "MODEL_UNAVAILABLE"


@pytest.mark.django_db
def test_prediction_requires_authentication(api_client, active_model):
    assert api_client.post(URL, HIGH_INPUT, format="json").status_code == 401


@pytest.mark.django_db
def test_users_see_only_their_own_predictions(user_client, admin_client, other_user, active_model):
    from rest_framework.test import APIClient

    other = APIClient()
    other.force_authenticate(other_user)
    theirs = other.post(URL, HIGH_INPUT, format="json").json()["data"]["id"]
    mine = user_client.post(URL, {**HIGH_INPUT, "spending_score": 5, "income": 30000, "activity_frequency": 5}, format="json").json()["data"]["id"]

    listed = [p["id"] for p in user_client.get(URL).json()["data"]["results"]]
    assert listed == [mine]
    assert user_client.get(f"{URL}{theirs}/").status_code == 404  # existence isn't revealed
    assert admin_client.get(URL).json()["data"]["count"] == 2


@pytest.mark.django_db
def test_filters_by_persona_and_search(admin_client, user_client, active_model):
    user_client.post(URL, HIGH_INPUT, format="json")
    user_client.post(URL, {**HIGH_INPUT, "spending_score": 5, "income": 30000, "activity_frequency": 5}, format="json")
    assert admin_client.get(URL, {"persona": "high_spender"}).json()["data"]["count"] == 1
    assert admin_client.get(URL, {"search": "ali"}).json()["data"]["count"] == 2
    assert admin_client.get(URL, {"search": "nobody"}).json()["data"]["count"] == 0


@pytest.mark.django_db
def test_stats(user_client, active_model):
    user_client.post(URL, HIGH_INPUT, format="json")
    data = user_client.get(f"{URL}stats/").json()["data"]
    assert data["total"] == 1 and data["by_persona"][0]["key"] == "high_spender"
    assert data["per_day"][0]["count"] == 1


@pytest.mark.django_db
def test_export_is_csv_and_audited(user_client, user, active_model):
    user_client.post(URL, HIGH_INPUT, format="json")
    res = user_client.get(f"{URL}export/")
    assert res.status_code == 200 and res["Content-Type"].startswith("text/csv")
    assert "attachment" in res["Content-Disposition"]
    lines = res.content.decode().strip().splitlines()
    assert lines[0].startswith("created_at,user,age") and len(lines) == 2
    log = ActivityLog.objects.get(action="DATA_EXPORT")
    assert log.user == user and log.metadata["rows"] == 1


def test_csv_cells_cannot_become_formulas():
    assert safe_cell("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
    assert safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert safe_cell("-12.5") == "-12.5" and safe_cell(-3) == "-3"
    assert safe_cell("+cmd") == "'+cmd"
