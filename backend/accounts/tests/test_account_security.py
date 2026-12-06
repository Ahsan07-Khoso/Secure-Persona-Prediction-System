"""Email verification, password reset, two-factor sign-in, sessions and social sign-in."""
import re
from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings
from django.core import mail
from rest_framework.test import APIClient

from accounts import oauth, totp
from accounts.models import SocialAccount, User, UserSession
from activity.models import ActivityLog
from conftest import PASSWORD
from notifications.models import EmailLog

COOKIE = settings.JWT_REFRESH_COOKIE["name"]
REGISTER = {
    "first_name": "Fatima", "last_name": "Shaikh", "username": "fatima_s", "email": "fatima@example.com",
    "phone": "", "age": 22, "gender": "FEMALE", "password": "Secure!Pass2026", "confirm_password": "Secure!Pass2026",
}


def login(client, identifier="ali", password=PASSWORD):
    return client.post("/api/auth/login/", {"identifier": identifier, "password": password}, format="json")


def link_from_last_email(param: str) -> str:
    body = mail.outbox[-1].body
    url = re.search(r"https?://\S+", body).group(0)
    return parse_qs(urlparse(url).query)[param][0]


# ---------------------------------------------------------------- email verification
@pytest.mark.django_db
def test_signup_sends_verification_email_and_blocks_sign_in_until_verified(api_client):
    res = api_client.post("/api/auth/register/", REGISTER, format="json")
    assert res.status_code == 201 and "inbox" in res.json()["message"]
    user = User.objects.get(username="fatima_s")
    assert user.email_verified is False
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["fatima@example.com"]
    assert "/verify-email?token=" in mail.outbox[0].body
    assert mail.outbox[0].alternatives and "Verify my email" in mail.outbox[0].alternatives[0][0]
    assert EmailLog.objects.get(kind="VERIFY_EMAIL").status == "SENT"

    blocked = login(api_client, "fatima_s", "Secure!Pass2026")
    assert blocked.status_code == 403 and blocked.json()["error_code"] == "EMAIL_NOT_VERIFIED"

    token = link_from_last_email("token")
    ok = api_client.post("/api/auth/verify-email/", {"token": token}, format="json")
    assert ok.status_code == 200 and ok.json()["data"]["email_verified"] is True
    assert ActivityLog.objects.filter(action="EMAIL_VERIFIED", user=user).exists()
    assert login(api_client, "fatima_s", "Secure!Pass2026").status_code == 200


@pytest.mark.django_db
def test_wrong_password_for_unverified_account_still_says_invalid_credentials(api_client):
    api_client.post("/api/auth/register/", REGISTER, format="json")
    res = login(api_client, "fatima_s", "Wrong!Pass2026")
    assert res.status_code == 401 and res.json()["error_code"] == "AUTHENTICATION_FAILED"


@pytest.mark.django_db
def test_tampered_or_reused_email_token(api_client):
    api_client.post("/api/auth/register/", REGISTER, format="json")
    token = link_from_last_email("token")
    bad = api_client.post("/api/auth/verify-email/", {"token": token[:-3] + "abc"}, format="json")
    assert bad.status_code == 400 and bad.json()["error_code"] == "LINK_INVALID"
    assert api_client.post("/api/auth/verify-email/", {"token": token}, format="json").status_code == 200
    again = api_client.post("/api/auth/verify-email/", {"token": token}, format="json")
    assert again.status_code == 200 and "already verified" in again.json()["message"]


@pytest.mark.django_db
def test_email_token_stops_working_when_the_address_changes(api_client):
    api_client.post("/api/auth/register/", REGISTER, format="json")
    token = link_from_last_email("token")
    User.objects.filter(username="fatima_s").update(email="other@example.com")
    assert api_client.post("/api/auth/verify-email/", {"token": token}, format="json").status_code == 400


@pytest.mark.django_db
def test_resend_verification_never_reveals_whether_an_account_exists(api_client):
    api_client.post("/api/auth/register/", REGISTER, format="json")
    mail.outbox.clear()
    _age_emails()  # past the per-address resend cooldown
    known = api_client.post("/api/auth/resend-verification/", {"email": "fatima@example.com"}, format="json")
    unknown = api_client.post("/api/auth/resend-verification/", {"email": "nobody@example.com"}, format="json")
    assert known.status_code == unknown.status_code == 200
    assert known.json()["message"] == unknown.json()["message"]
    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_changing_profile_email_requires_reverification(user_client, user):
    res = user_client.patch("/api/auth/profile/", {"email": "ali.new@example.com"}, format="json")
    assert res.status_code == 200 and "verification link" in res.json()["message"]
    user.refresh_from_db()
    assert user.email_verified is False and mail.outbox[-1].to == ["ali.new@example.com"]


# ---------------------------------------------------------------- password reset
@pytest.mark.django_db
def test_password_reset_flow_is_single_use_and_signs_out_everywhere(api_client, user):
    other_device = APIClient()
    login(other_device)
    res = api_client.post("/api/auth/password-reset/", {"email": "ALI@example.com"}, format="json")
    assert res.status_code == 200 and mail.outbox[-1].subject == "Reset your password"
    uid, token = link_from_last_email("uid"), link_from_last_email("token")

    weak = api_client.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": "password",
                                                                  "confirm_password": "password"}, format="json")
    assert weak.status_code == 400 and "new_password" in weak.json()["errors"]

    payload = {"uid": uid, "token": token, "new_password": "Fresh!Reset2026", "confirm_password": "Fresh!Reset2026"}
    assert api_client.post("/api/auth/password-reset/confirm/", payload, format="json").status_code == 200
    assert api_client.post("/api/auth/password-reset/confirm/", payload, format="json").json()["error_code"] == "LINK_INVALID"
    assert other_device.post("/api/auth/token/refresh/").status_code == 401
    assert login(api_client, password="Fresh!Reset2026").status_code == 200


@pytest.mark.django_db
def test_password_reset_for_unknown_email_sends_nothing(api_client):
    res = api_client.post("/api/auth/password-reset/", {"email": "ghost@example.com"}, format="json")
    assert res.status_code == 200 and len(mail.outbox) == 0


# ---------------------------------------------------------------- two-factor authentication
def _enable_2fa(client, user):
    setup = client.post("/api/auth/mfa/setup/").json()["data"]
    assert setup["otpauth_uri"].startswith("otpauth://totp/") and len(setup["secret"]) == 32
    bad = client.post("/api/auth/mfa/enable/", {"code": "000000"}, format="json")
    assert bad.status_code == 401 and bad.json()["error_code"] == "MFA_INVALID"
    res = client.post("/api/auth/mfa/enable/", {"code": totp.code_at(setup["secret"])}, format="json")
    assert res.status_code == 200
    user.refresh_from_db()
    assert user.mfa_enabled and setup["secret"] not in user.mfa_secret  # stored encrypted
    return setup["secret"], res.json()["data"]["recovery_codes"]


@pytest.mark.django_db
def test_two_factor_sign_in_requires_a_valid_code(api_client, user, user_client):
    secret, codes = _enable_2fa(user_client, user)
    assert len(codes) == 8

    first = login(api_client)
    data = first.json()["data"]
    assert first.status_code == 200 and data["mfa_required"] is True and "access" not in data
    assert COOKIE not in first.cookies

    wrong = api_client.post("/api/auth/mfa/verify/", {"ticket": data["mfa_ticket"], "code": "123456"}, format="json")
    assert wrong.status_code == 401
    assert ActivityLog.objects.filter(action="LOGIN_FAILED", user=user, metadata__reason="invalid 2FA code").exists()

    user.refresh_from_db()
    user.mfa_last_step = None  # the code used while enabling would otherwise count as already used
    user.save(update_fields=["mfa_last_step"])
    code = totp.code_at(secret)
    ok = api_client.post("/api/auth/mfa/verify/", {"ticket": data["mfa_ticket"], "code": code}, format="json")
    assert ok.status_code == 200 and ok.json()["data"]["access"] and COOKIE in ok.cookies
    replay = APIClient().post("/api/auth/mfa/verify/", {"ticket": login(APIClient()).json()["data"]["mfa_ticket"],
                                                        "code": code}, format="json")
    assert replay.status_code == 401  # the same code can't be used twice


@pytest.mark.django_db
def test_recovery_code_works_once(api_client, user, user_client):
    _secret, codes = _enable_2fa(user_client, user)
    ticket = login(api_client).json()["data"]["mfa_ticket"]
    assert api_client.post("/api/auth/mfa/verify/", {"ticket": ticket, "code": codes[0]}, format="json").status_code == 200
    ticket = login(APIClient()).json()["data"]["mfa_ticket"]
    assert APIClient().post("/api/auth/mfa/verify/", {"ticket": ticket, "code": codes[0]}, format="json").status_code == 401


@pytest.mark.django_db
def test_forged_mfa_ticket_is_rejected(api_client, user, user_client):
    _enable_2fa(user_client, user)
    res = api_client.post("/api/auth/mfa/verify/", {"ticket": "forged", "code": "123456"}, format="json")
    assert res.status_code == 401 and res.json()["error_code"] == "TOKEN_INVALID"


@pytest.mark.django_db
def test_disabling_2fa_needs_password_and_code(user_client, user):
    secret, codes = _enable_2fa(user_client, user)
    assert user_client.post("/api/auth/mfa/disable/", {"password": "nope", "code": codes[1]}, format="json").status_code == 400
    res = user_client.post("/api/auth/mfa/disable/", {"password": PASSWORD, "code": codes[1]}, format="json")
    assert res.status_code == 200 and res.json()["data"]["mfa_enabled"] is False


@pytest.mark.django_db
def test_admin_can_reset_a_users_2fa(admin_client, user, user_client):
    _enable_2fa(user_client, user)
    res = admin_client.post(f"/api/users/{user.pk}/reset-mfa/")
    assert res.status_code == 200 and res.json()["data"]["mfa_enabled"] is False


# ---------------------------------------------------------------- sessions
@pytest.mark.django_db
def test_sessions_are_listed_and_revoking_one_cuts_access_immediately(user):
    laptop, phone = APIClient(), APIClient()
    laptop_access = login(laptop).json()["data"]["access"]
    phone_access = login(phone).json()["data"]["access"]
    laptop.credentials(HTTP_AUTHORIZATION=f"Bearer {laptop_access}")
    phone.credentials(HTTP_AUTHORIZATION=f"Bearer {phone_access}")

    sessions = laptop.get("/api/auth/sessions/").json()["data"]
    assert len(sessions) == 2 and sum(s["is_current"] for s in sessions) == 1
    phone_session = next(s for s in sessions if not s["is_current"])

    assert laptop.delete(f"/api/auth/sessions/{phone_session['id']}/").status_code == 200
    assert phone.get("/api/auth/me/").status_code == 401           # access token rejected at once
    assert phone.post("/api/auth/token/refresh/").status_code == 401  # and it can't refresh
    assert laptop.get("/api/auth/me/").status_code == 200
    # Using the revoked session's old refresh token is not treated as theft (no TOKEN_REUSE alert).
    from data_protection.models import SecurityEvent
    assert not SecurityEvent.objects.filter(event_type="TOKEN_ABUSE").exists()


@pytest.mark.django_db
def test_refresh_keeps_the_same_session(api_client, user):
    login(api_client)
    for _ in range(3):
        assert api_client.post("/api/auth/token/refresh/").status_code == 200
    assert UserSession.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_sign_out_other_devices(user):
    a, b = APIClient(), APIClient()
    a.credentials(HTTP_AUTHORIZATION=f"Bearer {login(a).json()['data']['access']}")
    login(b)
    assert a.post("/api/auth/sessions/").status_code == 200
    assert b.post("/api/auth/token/refresh/").status_code == 401 and a.get("/api/auth/me/").status_code == 200


@pytest.mark.django_db
def test_sign_in_from_a_new_location_sends_a_notice(user):
    login(APIClient(), "ali")
    mail.outbox.clear()
    APIClient(REMOTE_ADDR="198.51.100.7").post("/api/auth/login/", {"identifier": "ali", "password": PASSWORD}, format="json")
    assert mail.outbox and mail.outbox[-1].subject == "New sign-in to your account"
    mail.outbox.clear()
    login(APIClient(), "ali")  # same address as before: no email
    assert not mail.outbox


# ---------------------------------------------------------------- social sign-in
@pytest.fixture
def google(settings, monkeypatch):
    settings.SOCIAL_AUTH = {**settings.SOCIAL_AUTH, "google": {"client_id": "cid", "client_secret": "secret"}}
    profile = {"value": oauth.SocialProfile("google", "g-123", "new.person@gmail.com", True, "New", "Person", "new.person")}
    monkeypatch.setattr(oauth, "exchange_code", lambda *a, **k: "provider-token")
    monkeypatch.setattr(oauth, "fetch_profile", lambda *a, **k: profile["value"])
    return profile


def _social_round_trip(client, provider="google"):
    start = client.get(f"/api/auth/social/{provider}/start/?next=/files")
    assert start.status_code == 302
    state = parse_qs(urlparse(start["Location"]).query)["state"][0]
    return client.get(f"/api/auth/social/{provider}/callback/?code=abc&state={state}")


@pytest.mark.django_db
def test_providers_endpoint_lists_only_configured_providers(api_client, google):
    assert [p["id"] for p in api_client.get("/api/auth/social/providers/").json()["data"]] == ["google"]


@pytest.mark.django_db
def test_social_sign_in_creates_a_verified_account(api_client, google):
    res = _social_round_trip(api_client)
    assert res.status_code == 302 and res["Location"].startswith("http://testserver.local/auth/complete?next=%2Ffiles")
    assert COOKIE in res.cookies  # the normal HttpOnly refresh cookie
    user = User.objects.get(email="new.person@gmail.com")
    assert user.email_verified and not user.has_usable_password() and user.role == "USER"
    assert SocialAccount.objects.filter(user=user, provider="google", provider_uid="g-123").exists()
    assert api_client.post("/api/auth/token/refresh/").status_code == 200


@pytest.mark.django_db
def test_social_sign_in_links_to_existing_account_with_same_verified_email(api_client, google, user):
    google["value"] = oauth.SocialProfile("google", "g-9", "ALI@example.com", True, "Ali", "", "ali")
    assert _social_round_trip(api_client).status_code == 302
    assert SocialAccount.objects.get(provider_uid="g-9").user == user
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_social_link_keeps_the_password_of_a_verified_account(api_client, google, user):
    google["value"] = oauth.SocialProfile("google", "g-9", "ali@example.com", True, "Ali", "", "ali")
    _social_round_trip(api_client)
    user.refresh_from_db()
    assert user.check_password(PASSWORD)


@pytest.mark.django_db
def test_social_link_neutralises_an_unverified_squatter_account(api_client, google, django_user_model):
    """Someone registered the victim's address first (never verified). When the real owner signs in with
    Google, the squatter's password, 2FA and sessions must stop working (pre-account takeover)."""
    squatter = django_user_model.objects.create_user("squat", "victim@gmail.com", PASSWORD, email_verified=False)
    squatter.mfa_enabled, squatter.mfa_secret = True, "JBSWY3DPEHPK3PXP"
    squatter.save()
    google["value"] = oauth.SocialProfile("google", "g-v", "victim@gmail.com", True, "Real", "Owner", "victim")
    res = _social_round_trip(api_client)
    squatter.refresh_from_db()
    assert squatter.email_verified and not squatter.has_usable_password()
    assert not squatter.mfa_enabled and squatter.mfa_secret == ""
    assert "/login/2fa" not in res["Location"]  # the squatter's 2FA no longer gates the real owner
    assert APIClient().post("/api/auth/login/", {"identifier": "squat", "password": PASSWORD},
                            format="json").status_code != 200


@pytest.mark.django_db
def test_unverified_provider_email_is_refused(api_client, google, user):
    google["value"] = oauth.SocialProfile("google", "g-10", "ali@example.com", False, "", "", "ali")
    res = _social_round_trip(api_client)
    assert "social_error=email_unverified" in res["Location"] and not SocialAccount.objects.exists()


@pytest.mark.django_db
def test_callback_with_wrong_state_is_rejected(api_client, google):
    api_client.get("/api/auth/social/google/start/")
    res = api_client.get("/api/auth/social/google/callback/?code=abc&state=forged")
    assert "social_error=state_mismatch" in res["Location"] and not User.objects.exists()


@pytest.mark.django_db
def test_callback_without_the_start_cookie_is_rejected(google):
    res = APIClient().get("/api/auth/social/google/callback/?code=abc&state=whatever")
    assert "social_error=expired" in res["Location"]


@pytest.mark.django_db
def test_social_sign_in_respects_2fa(api_client, google, user):
    google["value"] = oauth.SocialProfile("google", "g-9", "ali@example.com", True, "Ali", "", "ali")
    user.mfa_enabled = True
    user.save()
    res = _social_round_trip(api_client)
    assert "/login/2fa?ticket=" in res["Location"] and COOKIE not in res.cookies


@pytest.mark.django_db
def test_unconfigured_provider_redirects_with_error(api_client):
    res = api_client.get("/api/auth/social/facebook/start/")
    assert res.status_code == 302 and "provider_not_configured" in res["Location"]


def _age_emails(seconds: int = 120) -> None:
    from datetime import timedelta

    from django.utils import timezone

    EmailLog.objects.update(created_at=timezone.now() - timedelta(seconds=seconds))


@pytest.mark.django_db
def test_resend_and_reset_emails_have_a_per_address_cooldown(api_client, user):
    api_client.post("/api/auth/register/", REGISTER, format="json")
    mail.outbox.clear()
    for _ in range(3):  # same address within a minute: only the sign-up email exists, no new ones
        assert api_client.post("/api/auth/resend-verification/", {"email": "fatima@example.com"},
                               format="json").status_code == 200
    assert len(mail.outbox) == 0
    _age_emails()
    api_client.post("/api/auth/resend-verification/", {"email": "fatima@example.com"}, format="json")
    assert len(mail.outbox) == 1

    for _ in range(3):
        api_client.post("/api/auth/password-reset/", {"email": "ali@example.com"}, format="json")
    assert sum(1 for m in mail.outbox if m.subject == "Reset your password") == 1
