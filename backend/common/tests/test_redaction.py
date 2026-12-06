"""Pure-Python tests (no Django needed): secrets must never reach logs or activity metadata."""
from common.logging import redact, redact_mapping


def test_redact_key_value_text():
    out = redact('login attempt {"username": "ali", "password": "hunter22"}')
    assert "hunter22" not in out and "ali" in out


def test_redact_bearer_style_assignment():
    out = redact("refresh_token=eyJhbGciOi.abc.def user=5")
    assert "eyJhbGciOi" not in out and "user=5" in out


def test_redact_nested_mapping():
    data = {"user": "ali", "Password": "x", "nested": [{"access": "tok", "ok": 1}]}
    assert redact_mapping(data) == {"user": "ali", "Password": "***", "nested": [{"access": "***", "ok": 1}]}
