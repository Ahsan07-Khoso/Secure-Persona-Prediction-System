"""POST /api/assistant/chat/ with real database answers and role checks."""
import pytest

URL = "/api/assistant/chat/"


def ask(client, message):
    res = client.post(URL, {"message": message}, format="json")
    assert res.status_code == 200, res.json()
    return res.json()["data"]


@pytest.mark.django_db
def test_anonymous_visitors_get_general_answers_only(api_client):
    assert ask(api_client, "what is a persona")["intent"] == "faq_persona"
    reply = ask(api_client, "what is my risk score")
    assert "Sign in" in reply["reply"]


@pytest.mark.django_db
def test_user_gets_own_data(user_client, user):
    assert "no open alerts" in ask(user_client, "do I have any alerts")["reply"]
    assert "haven't uploaded" in ask(user_client, "how many files do i have")["reply"]
    assert "/100" in ask(user_client, "what is my risk score")["reply"]
    assert "Email verified: **yes**" in ask(user_client, "is my account secure")["reply"]


@pytest.mark.django_db
def test_admin_questions_are_refused_for_users_and_answered_for_admins(user_client, admin_client):
    assert "only available to administrators" in ask(user_client, "security summary")["reply"]
    assert "Last 24 hours" in ask(admin_client, "security summary")["reply"]
    assert "Two-factor coverage" in ask(admin_client, "admins without 2fa")["reply"]


@pytest.mark.django_db
def test_inline_prediction_runs_the_real_model(user_client, user, active_model):
    reply = ask(user_client, "predict age 40 income 60000 spending 55 activity 12")
    assert reply["intent"] == "predict_inline" and "Predicted persona" in reply["reply"]
    from predictions.models import Prediction

    assert Prediction.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_inline_prediction_validates_ranges(user_client, active_model):
    reply = ask(user_client, "predict age 5 income 60000 spending 55 activity 12")
    assert "out of range" in reply["reply"]


@pytest.mark.django_db
def test_message_length_is_limited(user_client):
    assert user_client.post(URL, {"message": "x" * 600}, format="json").status_code == 400
