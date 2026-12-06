"""Social sign-in helpers (accounts/oauth.py). No database or network: HTTP is faked."""
import base64
import hashlib
import urllib.parse

import pytest

from accounts import oauth


def _query(url: str) -> dict:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))


def test_google_authorize_url_uses_state_and_pkce():
    verifier, challenge = oauth.pkce_pair()
    url = oauth.authorize_url(oauth.GOOGLE, client_id="cid", redirect_uri="https://x.test/cb", state="st", code_challenge=challenge)
    q = _query(url)
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert q["state"] == "st" and q["response_type"] == "code" and q["redirect_uri"] == "https://x.test/cb"
    assert q["code_challenge_method"] == "S256"
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    assert q["code_challenge"] == expected
    assert 43 <= len(verifier) <= 128  # RFC 7636 length limits


def test_providers_without_pkce_do_not_send_a_challenge():
    url = oauth.authorize_url(oauth.GITHUB, client_id="cid", redirect_uri="https://x/cb", state="s", code_challenge="c")
    assert "code_challenge" not in _query(url)
    fb = oauth.facebook("v26.0")
    assert fb.authorize_url == "https://www.facebook.com/v26.0/dialog/oauth"


def test_state_values_are_unique_and_long():
    states = {oauth.new_state() for _ in range(50)}
    assert len(states) == 50 and all(len(s) >= 40 for s in states)


@pytest.mark.parametrize("value,expected", [
    ("/files", "/files"), ("/predict?x=1", "/predict?x=1"), (None, "/dashboard"), ("", "/dashboard"),
    ("https://evil.test/", "/dashboard"), ("//evil.test", "/dashboard"), ("/\\evil.test", "/dashboard"),
    ("dashboard", "/dashboard"),
])
def test_safe_next_blocks_open_redirects(value, expected):
    assert oauth.safe_next(value) == expected


def test_exchange_code_sends_verifier_only_for_pkce_providers():
    calls = []

    def fake(method, url, headers, body):
        calls.append(dict(urllib.parse.parse_qsl(body.decode())))
        return {"access_token": "tok"}

    assert oauth.exchange_code(oauth.GOOGLE, code="c", client_id="i", client_secret="s", redirect_uri="r",
                               code_verifier="v" * 50, fetch=fake) == "tok"
    oauth.exchange_code(oauth.GITHUB, code="c", client_id="i", client_secret="s", redirect_uri="r",
                        code_verifier="v" * 50, fetch=fake)
    assert calls[0]["code_verifier"] == "v" * 50 and "code_verifier" not in calls[1]
    assert calls[0]["grant_type"] == "authorization_code"


def test_exchange_code_failure_is_reported():
    with pytest.raises(oauth.OAuthError) as info:
        oauth.exchange_code(oauth.GOOGLE, code="c", client_id="i", client_secret="s", redirect_uri="r",
                            code_verifier=None, fetch=lambda *a: {"error": "invalid_grant"})
    assert info.value.code == "token_exchange_failed"


def test_google_profile_requires_verified_email_flag():
    p = oauth.parse_google({"sub": "123", "email": "Ali@Gmail.com", "email_verified": True, "given_name": "Ali", "family_name": "Khan"})
    assert (p.uid, p.email, p.email_verified, p.first_name) == ("123", "ali@gmail.com", True, "Ali")
    assert oauth.parse_google({"sub": "1", "email": "a@b.c", "email_verified": False}).email_verified is False
    with pytest.raises(oauth.OAuthError):
        oauth.parse_google({"email": "a@b.c"})


def test_facebook_profile_without_email_is_not_verified():
    p = oauth.parse_facebook({"id": "99", "name": "Sara Ahmed"})
    assert (p.email, p.email_verified, p.first_name, p.last_name, p.username_hint) == ("", False, "Sara", "Ahmed", "fb99")


def test_github_uses_primary_verified_email():
    emails = [{"email": "old@x.com", "verified": False, "primary": False},
              {"email": "Main@X.com", "verified": True, "primary": True},
              {"email": "alt@x.com", "verified": True, "primary": False}]
    p = oauth.parse_github({"id": 7, "login": "octo", "name": "Octo Cat"}, emails)
    assert (p.uid, p.email, p.email_verified, p.username_hint, p.last_name) == ("7", "main@x.com", True, "octo", "Cat")
    assert oauth.parse_github({"id": 8, "login": "x"}, []).email_verified is False


def test_fetch_profile_dispatches_to_the_right_endpoints():
    seen = []

    def fake(method, url, headers, body):
        seen.append(url)
        if "user/emails" in url:
            return [{"email": "a@b.c", "verified": True, "primary": True}]
        return {"id": 1, "login": "a"}

    oauth.fetch_profile(oauth.GITHUB, "tok", fetch=fake)
    assert seen == ["https://api.github.com/user", "https://api.github.com/user/emails"]
