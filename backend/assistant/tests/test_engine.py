"""Offline assistant: intent detection, role checks, entity extraction. No database needed."""
import pytest

from assistant.engine import Viewer, detect, respond
from assistant.nlu import extract_prediction_fields, tokens

USER = Viewer(authenticated=True, is_admin=False, name="Ali")
ADMIN = Viewer(authenticated=True, is_admin=True, name="Admin")
ANON = Viewer(authenticated=False)


class FakeData:
    def __init__(self):
        self.calls = []

    def answer(self, intent, message):
        self.calls.append(intent)
        return f"data for {intent}", [("Open", "/somewhere")]


@pytest.mark.parametrize("message,intent", [
    ("hi", "greet"),
    ("thank you so much", "thanks"),
    ("What is a persona?", "faq_persona"),
    ("why did you choose 5 clusters", "faq_why_k5"),
    ("how is my persona predicted", "faq_how_prediction"),
    ("is confidence a probability?", "faq_certainty"),
    ("Are my files encrypted?", "faq_encryption"),
    ("i forgot my pasword", "faq_reset_password"),          # typo
    ("how do i turn on two-factor authentication", "faq_2fa"),
    ("I lost my phone with the authenticator", "faq_2fa_lost"),
    ("my account is locked", "faq_lockout"),
    ("didn't receive the verification email", "faq_verify_email"),
    ("can I login with google", "faq_social"),
    ("what is my persona", "my_persona"),
    ("do I have any alerts", "my_alerts"),
    ("what is my risk score", "my_risk"),
    ("which devices are logged in", "my_sessions"),
    ("give me a security summary", "admin_summary"),
    ("highest risk users", "admin_risky_users"),
    ("show locked accounts", "admin_locked_users"),
    ("what is the random forest accuracy", "admin_model"),
    ("what can you do", "help"),
])
def test_intents_are_recognised(message, intent):
    assert detect(message)[0] == intent, (message, detect(message))


def test_nonsense_falls_back_with_suggestions():
    reply = respond("purple elephants dance quietly", USER)
    assert reply.intent == "fallback" and reply.suggestions


def test_inline_prediction_is_detected_and_parsed():
    message = "predict age 38, income 75k, spending score 82 and activity 20"
    assert detect(message) == ("predict_inline", 1.0)
    assert extract_prediction_fields(message) == {"age": 38, "income": 75000, "spending_score": 82, "activity_frequency": 20}
    assert extract_prediction_fields("income is 1,250,000 and age: 41") == {"income": 1250000, "age": 41}


def test_data_intents_require_sign_in():
    data = FakeData()
    reply = respond("what is my persona", ANON, data)
    assert "Sign in" in reply.text and data.calls == []


def test_admin_intents_are_refused_for_normal_users():
    data = FakeData()
    reply = respond("highest risk users", USER, data)
    assert "only available to administrators" in reply.text and data.calls == []


def test_admin_intents_reach_the_data_provider_for_admins():
    data = FakeData()
    reply = respond("highest risk users", ADMIN, data)
    assert data.calls == ["admin_risky_users"] and reply.text == "data for admin_risky_users"
    assert reply.links == [{"label": "Open", "to": "/somewhere"}]


def test_admin_only_links_are_hidden_from_users():
    assert respond("why kmeans", USER).links == []
    assert respond("why kmeans", ADMIN).links


def test_long_messages_are_truncated_and_empty_is_handled():
    assert respond("", USER).intent == "empty"
    assert respond("what is a persona " + "x" * 5000, USER).intent in {"faq_persona", "fallback"}


def test_tokeniser_normalises_synonyms():
    assert "twofactor" in tokens("Enable 2FA please") and "login" in tokens("sign in with Google")


@pytest.mark.parametrize("question,intent", [
    ("how can I send this file to my colleague", "faq_share_file"),
    ("where do I find files someone shared with me", "faq_shared_with_me"),
    ("why does it ask my password to show the persona", "faq_persona_view"),
    ("can I download my recommendations as a text file", "faq_recommendation_file"),
    ("can another company see our files", "faq_join_company"),
    ("I have an invite code, how do I join", "faq_join_company"),
])
def test_version3_questions(question, intent):
    assert detect(question)[0] == intent
