import pytest

from recommendations.models import Recommendation
from recommendations.services import recommendations_for


@pytest.mark.django_db
def test_age_specific_persona_falls_back_to_its_spending_tier():
    recs = recommendations_for("high_spender_older")
    assert recs and all(r.persona_key == "high_spender" for r in recs)


@pytest.mark.django_db
def test_exact_key_wins_when_available():
    Recommendation.objects.create(persona_key="high_spender_older", title="Older premium", body="x", priority=1)
    assert [r.title for r in recommendations_for("high_spender_older")] == ["Older premium"]


@pytest.mark.django_db
def test_unknown_persona_gets_nothing():
    assert recommendations_for("segment_9") == [] and recommendations_for(None) == []


@pytest.mark.django_db
def test_my_recommendations_endpoint(user_client, active_model):
    from conftest import HIGH_INPUT
    assert user_client.get("/api/recommendations/").json()["data"] == []
    user_client.post("/api/predictions/", HIGH_INPUT, format="json")
    assert user_client.get("/api/recommendations/").json()["data"][0]["persona_key"] == "high_spender"
