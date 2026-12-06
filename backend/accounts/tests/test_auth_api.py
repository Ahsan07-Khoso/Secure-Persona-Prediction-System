"""Phase 6: registration, login, refresh rotation, logout, profile and password change."""
from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from activity.models import ActivityLog
from accounts.models import User
from conftest import PASSWORD

COOKIE = settings.JWT_REFRESH_COOKIE["name"]
REGISTER = {
    "first_name": "Fatima", "last_name": "Shaikh", "username": "fatima_s", "email": "Fatima@Example.com",
    "phone": "+92 300 1234567", "age": 22, "gender": "FEMALE",
    "password": "Secure!Pass2026", "confirm_password": "Secure!Pass2026",
}


def login(client, identifier="ali", password=PASSWORD):
    return client.post("/api/auth/login/", {"identifier": identifier, "password": password}, format="json")


# ---------------------------------------------------------------- registration
@pytest.mark.django_db
def test_register_creates_normal_user_with_hashed_password(api_client):
    res = api_client.post("/api/auth/register/", {**REGISTER, "role": "ADMIN"}, format="json")
    assert res.status_code == 201, res.json()
    body = res.json()
    assert body["success"] is True and body["data"]["username"] == "fatima_s"
    assert "password" not in body["data"]
    user = User.objects.get(username="fatima_s")
    assert user.role == "USER"  # role in the request body is ignored
    assert user.email == "fatima@example.com"
    assert user.password.startswith(("pbkdf2_", "md5$")) and user.check_password("Secure!Pass2026")
    assert ActivityLog.objects.filter(user=user, action="REGISTER").exists()


@pytest.mark.django_db
def test_register_rejects_duplicates_case_insensitively(api_client, user):
    res = api_client.post("/api/auth/register/", {**REGISTER, "username": "ALI", "email": "ALI@example.com"}, format="json")
    assert res.status_code == 400
    errors = res.json()["errors"]
    assert "username" in errors and "email" in errors


@pytest.mark.django_db
@pytest.mark.parametrize("password", ["short1!", "12345678901", "password123", "fatima_s2026"])
def test_register_enforces_password_policy(api_client, password):
    res = api_client.post("/api/auth/register/", {**REGISTER, "password": password, "confirm_password": password}, format="json")
    assert res.status_code == 400 and "password" in res.json()["errors"]


@pytest.mark.django_db
def test_register_requires_matching_confirmation(api_client):
    res = api_client.post("/api/auth/register/", {**REGISTER, "confirm_password": "Different!Pass1"}, format="json")
    assert res.status_code == 400 and "confirm_password" in res.json()["errors"]


# ---------------------------------------------------------------- login
@pytest.mark.django_db
@pytest.mark.parametrize("identifier", ["ali", "ALI", "ali@example.com", "Ali@Example.com"])
def test_login_with_username_or_email_sets_httponly_cookie(api_client, user, identifier):
    res = login(api_client, identifier)
    assert res.status_code == 200, res.json()
    data = res.json()["data"]
    assert data["access"] and data["user"]["username"] == "ali"
    cookie = res.cookies[COOKIE]
    assert cookie["httponly"] and cookie["samesite"] == "Strict" and cookie["path"] == "/api/auth/"
    assert "refresh" not in data  # the refresh token is never in the body
    user.refresh_from_db()
    assert user.last_login is not None


@pytest.mark.django_db
def test_wrong_password_and_unknown_user_look_identical(api_client, user):
    wrong = login(api_client, "ali", "not-the-password")
    unknown = login(api_client, "nobody", "not-the-password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error_code"] == "AUTHENTICATION_FAILED"


@pytest.mark.django_db
def test_failed_login_is_logged_without_the_password(api_client, user):
    login(api_client, "ali", "not-the-password")
    log = ActivityLog.objects.get(action="LOGIN_FAILED")
    assert log.user == user and log.metadata["identifier"] == "ali"
    assert "not-the-password" not in str(log.metadata) + log.description


@pytest.mark.django_db
def test_locked_account_cannot_sign_in_even_with_correct_password(api_client, user):
    user.locked_until = timezone.now() + timedelta(minutes=10)
    user.save()
    res = login(api_client)
    assert res.status_code == 403 and res.json()["error_code"] == "ACCOUNT_LOCKED"


@pytest.mark.django_db
def test_expired_lock_allows_sign_in(api_client, user):
    user.locked_until = timezone.now() - timedelta(minutes=1)
    user.save()
    assert login(api_client).status_code == 200


@pytest.mark.django_db
def test_deactivated_account_reported_only_with_correct_password(api_client, user):
    user.is_active = False
    user.save()
    assert login(api_client).json()["error_code"] == "ACCOUNT_DISABLED"
    assert login(api_client, "ali", "wrong").json()["error_code"] == "AUTHENTICATION_FAILED"


# ---------------------------------------------------------------- tokens
@pytest.mark.django_db
def test_access_token_authenticates_me(api_client, user):
    access = login(api_client).json()["data"]["access"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    res = client.get("/api/auth/me/")
    assert res.status_code == 200 and res.json()["data"]["email"] == "ali@example.com"


@pytest.mark.django_db
def test_me_requires_authentication(api_client):
    res = api_client.get("/api/auth/me/")
    assert res.status_code == 401 and res.json()["error_code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.django_db
def test_garbage_bearer_token_is_rejected(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not.a.token")
    res = api_client.get("/api/auth/me/")
    assert res.status_code == 401 and res.json()["error_code"] in {"TOKEN_INVALID", "AUTHENTICATION_FAILED"}


@pytest.mark.django_db
def test_refresh_rotates_and_old_token_cannot_be_reused(api_client, user):
    login(api_client)
    first = api_client.cookies[COOKIE].value
    res = api_client.post("/api/auth/token/refresh/")
    assert res.status_code == 200 and res.json()["data"]["access"]
    second = api_client.cookies[COOKIE].value
    assert second != first

    attacker = APIClient()
    attacker.cookies[COOKIE] = first
    replay = attacker.post("/api/auth/token/refresh/")
    assert replay.status_code == 401 and replay.json()["error_code"] == "TOKEN_INVALID"


@pytest.mark.django_db
def test_refresh_without_cookie_is_401(api_client):
    res = api_client.post("/api/auth/token/refresh/")
    assert res.status_code == 401 and res.json()["error_code"] == "TOKEN_INVALID"


@pytest.mark.django_db
def test_refresh_refuses_untrusted_origin(api_client, user):
    login(api_client)
    res = api_client.post("/api/auth/token/refresh/", HTTP_ORIGIN="https://evil.example")
    assert res.status_code == 401


@pytest.mark.django_db
def test_refresh_fails_after_user_is_deactivated(api_client, user):
    login(api_client)
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert api_client.post("/api/auth/token/refresh/").status_code == 401


@pytest.mark.django_db
def test_logout_revokes_refresh_token_and_clears_cookie(api_client, user):
    login(api_client)
    token = api_client.cookies[COOKIE].value
    res = api_client.post("/api/auth/logout/")
    assert res.status_code == 200 and res.cookies[COOKIE].value == ""
    reuse = APIClient()
    reuse.cookies[COOKIE] = token
    assert reuse.post("/api/auth/token/refresh/").status_code == 401
    assert ActivityLog.objects.filter(user=user, action="LOGOUT").exists()


@pytest.mark.django_db
def test_logout_without_session_still_succeeds(api_client):
    assert api_client.post("/api/auth/logout/").status_code == 200


# ---------------------------------------------------------------- profile & password
@pytest.mark.django_db
def test_profile_update_and_duplicate_email(user_client, user, other_user):
    res = user_client.patch("/api/auth/profile/", {"first_name": "Ali", "last_name": "Khan", "phone": "0300 1234567"}, format="json")
    assert res.status_code == 200 and res.json()["data"]["last_name"] == "Khan"
    log = ActivityLog.objects.get(action="PROFILE_UPDATE")
    assert set(log.metadata["fields"]) == {"last_name", "phone"}

    dup = user_client.patch("/api/auth/profile/", {"email": "SARA@example.com"}, format="json")
    assert dup.status_code == 400 and "email" in dup.json()["errors"]


@pytest.mark.django_db
def test_profile_cannot_change_role(user_client, user):
    user_client.patch("/api/auth/profile/", {"role": "ADMIN"}, format="json")
    user.refresh_from_db()
    assert user.role == "USER"


@pytest.mark.django_db
def test_change_password_revokes_other_sessions(api_client, user):
    other_device = APIClient()
    login(other_device)
    login(api_client)
    access = api_client.post("/api/auth/token/refresh/").json()["data"]["access"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    res = api_client.put("/api/auth/change-password/", {
        "old_password": PASSWORD, "new_password": "Brand-New!Pass77", "confirm_password": "Brand-New!Pass77"}, format="json")
    assert res.status_code == 200, res.json()
    assert other_device.post("/api/auth/token/refresh/").status_code == 401   # signed out
    assert api_client.post("/api/auth/token/refresh/").status_code == 200     # this session continues
    user.refresh_from_db()
    assert user.check_password("Brand-New!Pass77")


@pytest.mark.django_db
def test_change_password_requires_correct_old_password(user_client):
    res = user_client.put("/api/auth/change-password/", {
        "old_password": "wrong", "new_password": "Brand-New!Pass77", "confirm_password": "Brand-New!Pass77"}, format="json")
    assert res.status_code == 400 and "old_password" in res.json()["errors"]
