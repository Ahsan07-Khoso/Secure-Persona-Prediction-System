"""
Social sign-in (OAuth 2.0 authorization-code flow) for Google, Facebook and GitHub.

Security properties (OWASP / RFC 6749 + RFC 7636 + RFC 9700 recommendations):

* Server-side ("confidential client") flow: the client secret and the provider's access token
  never reach the browser. The browser only ever sees our own session cookie.
* `state`: a random value bound to an HttpOnly cookie set when the flow starts, so a callback
  can't be forged or replayed from another browser (login CSRF).
* PKCE (S256) where the provider supports it, so an intercepted authorization code is useless.
* Only *verified* email addresses from the provider are trusted for creating or linking accounts.

This module contains no Django code (the views live in accounts/social_views.py), so the URL
building, PKCE and profile parsing are unit-tested without a database or network.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

TIMEOUT_SECONDS = 10


class OAuthError(Exception):
    """A provider step failed. `code` is safe to show in a redirect (no provider details)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    authorize_url: str
    token_url: str
    scope: str
    pkce: bool
    extra_authorize_params: tuple[tuple[str, str], ...] = ()


def facebook(graph_version: str = "v26.0") -> Provider:
    return Provider(
        id="facebook", name="Facebook",
        authorize_url=f"https://www.facebook.com/{graph_version}/dialog/oauth",
        token_url=f"https://graph.facebook.com/{graph_version}/oauth/access_token",
        scope="email,public_profile", pkce=False,
    )


GOOGLE = Provider(
    id="google", name="Google",
    authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
    token_url="https://oauth2.googleapis.com/token",
    scope="openid email profile", pkce=True,
    extra_authorize_params=(("prompt", "select_account"),),
)
GITHUB = Provider(
    id="github", name="GitHub",
    authorize_url="https://github.com/login/oauth/authorize",
    token_url="https://github.com/login/oauth/access_token",
    scope="read:user user:email", pkce=False,
    extra_authorize_params=(("allow_signup", "true"),),
)


def all_providers(graph_version: str = "v26.0") -> dict[str, Provider]:
    return {p.id: p for p in (GOOGLE, facebook(graph_version), GITHUB)}


# ----------------------------------------------------------------------------- flow helpers
def new_state() -> str:
    return secrets.token_urlsafe(32)


def pkce_pair() -> tuple[str, str]:
    """(code_verifier, code_challenge) with the S256 method."""
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def authorize_url(provider: Provider, *, client_id: str, redirect_uri: str, state: str, code_challenge: str | None) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": provider.scope,
        "state": state,
        **dict(provider.extra_authorize_params),
    }
    if provider.pkce and code_challenge:
        params["code_challenge"] = code_challenge
        params["code_challenge_method"] = "S256"
    return f"{provider.authorize_url}?{urllib.parse.urlencode(params)}"


def safe_next(path: str | None) -> str:
    """Only allow same-site relative paths after sign-in (prevents open redirects)."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path or "://" in path:
        return "/dashboard"
    return path[:200]


# ----------------------------------------------------------------------------- HTTP
Fetch = Callable[[str, str, dict[str, str], bytes | None], dict[str, Any] | list[Any]]


def http_json(method: str, url: str, headers: dict[str, str], body: bytes | None = None):
    """Minimal JSON HTTP client (standard library only)."""
    request = urllib.request.Request(url, data=body, method=method, headers={"Accept": "application/json",
                                                                              "User-Agent": "SecurePersona/1.0", **headers})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URLs
            return json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        raise OAuthError("provider_error", f"{url} answered {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise OAuthError("provider_unreachable", str(exc)) from exc


def exchange_code(provider: Provider, *, code: str, client_id: str, client_secret: str, redirect_uri: str,
                  code_verifier: str | None, fetch: Fetch = http_json) -> str:
    """Trade the authorization code for an access token (server to server)."""
    form = {"client_id": client_id, "client_secret": client_secret, "code": code,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code"}
    if provider.pkce and code_verifier:
        form["code_verifier"] = code_verifier
    body = urllib.parse.urlencode(form).encode()
    data = fetch("POST", provider.token_url, {"Content-Type": "application/x-www-form-urlencoded"}, body)
    token = data.get("access_token") if isinstance(data, dict) else None
    if not token:
        raise OAuthError("token_exchange_failed", str(data.get("error", "no access_token")) if isinstance(data, dict) else "")
    return token


@dataclass(frozen=True)
class SocialProfile:
    provider: str
    uid: str
    email: str
    email_verified: bool
    first_name: str
    last_name: str
    username_hint: str


def fetch_profile(provider: Provider, access_token: str, *, graph_version: str = "v26.0",
                  fetch: Fetch = http_json) -> SocialProfile:
    auth = {"Authorization": f"Bearer {access_token}"}
    if provider.id == "google":
        data = fetch("GET", "https://openidconnect.googleapis.com/v1/userinfo", auth, None)
        return parse_google(data)
    if provider.id == "facebook":
        fields = "id,email,first_name,last_name,name"
        data = fetch("GET", f"https://graph.facebook.com/{graph_version}/me?fields={fields}", auth, None)
        return parse_facebook(data)
    if provider.id == "github":
        gh = {**auth, "Accept": "application/vnd.github+json"}
        user = fetch("GET", "https://api.github.com/user", gh, None)
        emails = fetch("GET", "https://api.github.com/user/emails", gh, None)
        return parse_github(user, emails)
    raise OAuthError("unknown_provider")


def _split_name(full: str) -> tuple[str, str]:
    parts = (full or "").strip().split()
    return (parts[0], " ".join(parts[1:])) if parts else ("", "")


def parse_google(data: dict) -> SocialProfile:
    if not data.get("sub"):
        raise OAuthError("profile_incomplete")
    email = (data.get("email") or "").strip().lower()
    return SocialProfile("google", str(data["sub"]), email, bool(data.get("email_verified")) and bool(email),
                         data.get("given_name", "") or "", data.get("family_name", "") or "", email.split("@")[0])


def parse_facebook(data: dict) -> SocialProfile:
    if not data.get("id"):
        raise OAuthError("profile_incomplete")
    email = (data.get("email") or "").strip().lower()
    first, last = data.get("first_name"), data.get("last_name")
    if not first and not last:
        first, last = _split_name(data.get("name", ""))
    # Facebook only returns an email address the person has confirmed with Facebook.
    return SocialProfile("facebook", str(data["id"]), email, bool(email), first or "", last or "",
                         email.split("@")[0] if email else f"fb{data['id']}")


def parse_github(user: dict, emails: list | dict) -> SocialProfile:
    if not user.get("id"):
        raise OAuthError("profile_incomplete")
    chosen = ""
    if isinstance(emails, list):
        verified = [e for e in emails if isinstance(e, dict) and e.get("verified")]
        primary = [e for e in verified if e.get("primary")]
        chosen = ((primary or verified or [{}])[0].get("email") or "").strip().lower()
    first, last = _split_name(user.get("name") or "")
    return SocialProfile("github", str(user["id"]), chosen, bool(chosen), first, last, user.get("login") or "")
