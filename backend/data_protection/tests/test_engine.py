"""Phase 10: each DLP rule — threshold, cooldown, action taken, alert."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from activity.models import ActivityLog
from activity.services import record_activity
from alerts.models import Alert
from conftest import PASSWORD
from data_protection import engine
from data_protection.models import DetectionRule, SecurityEvent

COOKIE = settings.JWT_REFRESH_COOKIE["name"]


def fail_login(client, identifier="ali"):
    return client.post("/api/auth/login/", {"identifier": identifier, "password": "wrong-password"}, format="json")


def req(user, ip="10.1.1.1"):
    request = APIRequestFactory().get("/api/files/1/download/", REMOTE_ADDR=ip)
    request.user = user
    return request


def fake_file(owner, sensitivity, pk=1):
    return SimpleNamespace(pk=pk, sensitivity=sensitivity, original_filename="salaries.xlsx", owner=owner,
                           get_sensitivity_display=lambda: sensitivity.replace("_", " ").title())


# ---------------------------------------------------------------- failed sign-ins
@pytest.mark.django_db
def test_below_threshold_nothing_happens(api_client, user):
    for _ in range(4):
        fail_login(api_client)
    assert not SecurityEvent.objects.exists()
    user.refresh_from_db()
    assert not user.is_locked


@pytest.mark.django_db
def test_fifth_failure_locks_account_and_raises_alert(api_client, user):
    for _ in range(5):
        fail_login(api_client)
    user.refresh_from_db()
    assert user.is_locked
    event = SecurityEvent.objects.get()
    assert (event.event_type, event.action_taken, event.severity, event.user) == ("MULTIPLE_FAILED_ATTEMPTS", "ACCOUNT_LOCKED", "HIGH", user)
    assert Alert.objects.get().security_event == event
    assert ActivityLog.objects.filter(action="LOGIN_FAILED", severity="HIGH").exists()  # triggering entry flagged
    ok = api_client.post("/api/auth/login/", {"identifier": "ali", "password": PASSWORD}, format="json")
    assert ok.status_code == 403 and ok.json()["error_code"] == "ACCOUNT_LOCKED"


@pytest.mark.django_db
def test_cooldown_folds_repeats_into_one_event_and_one_alert(api_client, user):
    for _ in range(8):
        fail_login(api_client)
    assert SecurityEvent.objects.count() == 1 and Alert.objects.count() == 1
    assert SecurityEvent.objects.get().hit_count == 4  # attempts 5, 6, 7, 8


@pytest.mark.django_db
def test_failures_across_unknown_accounts_from_one_ip(api_client):
    for i in range(5):
        fail_login(api_client, f"nobody{i}")
    event = SecurityEvent.objects.get()
    assert event.user is None and event.source_ip == "127.0.0.1" and event.action_taken == "ALERTED"


@pytest.mark.django_db
def test_disabled_rule_does_nothing(api_client, user):
    DetectionRule.objects.filter(code="FAILED_LOGIN_BURST").update(is_enabled=False)
    for _ in range(10):
        fail_login(api_client)
    user.refresh_from_db()
    assert not SecurityEvent.objects.exists() and not user.is_locked


@pytest.mark.django_db
def test_admin_threshold_change_takes_effect_immediately(api_client, admin_client, user):
    rule = DetectionRule.objects.get(code="FAILED_LOGIN_BURST")
    assert admin_client.patch(f"/api/security/rules/{rule.pk}/", {"threshold": 2}, format="json").status_code == 200
    fail_login(api_client)
    fail_login(api_client)
    user.refresh_from_db()
    assert user.is_locked


# ---------------------------------------------------------------- unauthorised requests (middleware)
@pytest.mark.django_db
def test_repeated_forbidden_requests_raise_unauthorized_access(user_client, user):
    for _ in range(4):
        user_client.get("/api/users/")
    assert ActivityLog.objects.filter(action="UNAUTHORIZED_REQUEST", user=user).count() == 4
    assert not SecurityEvent.objects.exists()
    user_client.get("/api/users/")
    event = SecurityEvent.objects.get()
    assert event.event_type == "UNAUTHORIZED_ACCESS" and event.user == user and Alert.objects.count() == 1


@pytest.mark.django_db
def test_anonymous_probing_is_recorded(api_client):
    api_client.get("/api/predictions/")
    log = ActivityLog.objects.get(action="UNAUTHORIZED_REQUEST")
    assert log.user is None and log.status_code == 401 and "AUTHENTICATION_REQUIRED" in log.description


@pytest.mark.django_db
def test_expired_or_invalid_tokens_are_not_counted(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not.a.token")
    for _ in range(6):
        assert api_client.get("/api/auth/me/").status_code == 401
    assert not ActivityLog.objects.filter(action="UNAUTHORIZED_REQUEST").exists()


@pytest.mark.django_db
def test_anonymous_session_restore_is_not_counted(api_client):
    for _ in range(6):
        api_client.post("/api/auth/token/refresh/")  # every visitor's page load does this
    assert not ActivityLog.objects.filter(action="UNAUTHORIZED_REQUEST").exists()


# ---------------------------------------------------------------- refresh token reuse
def _login(client):
    client.post("/api/auth/login/", {"identifier": "ali", "password": PASSWORD}, format="json")
    return client.cookies[COOKIE].value


@pytest.mark.django_db
def test_replayed_refresh_token_revokes_every_session(api_client, user):
    stolen = _login(api_client)
    assert api_client.post("/api/auth/token/refresh/").status_code == 200  # legitimate rotation
    BlacklistedToken.objects.update(blacklisted_at=timezone.now() - timedelta(minutes=5))

    attacker = APIClient()
    attacker.cookies[COOKIE] = stolen
    assert attacker.post("/api/auth/token/refresh/").status_code == 401
    event = SecurityEvent.objects.get()
    assert event.event_type == "TOKEN_ABUSE" and event.action_taken == "BLOCKED" and event.user == user
    assert api_client.post("/api/auth/token/refresh/").status_code == 401  # the victim's current session too


@pytest.mark.django_db
def test_simultaneous_refresh_within_grace_is_not_an_attack(api_client, user):
    old = _login(api_client)
    api_client.post("/api/auth/token/refresh/")
    other_tab = APIClient()
    other_tab.cookies[COOKIE] = old
    assert other_tab.post("/api/auth/token/refresh/").status_code == 401
    assert not SecurityEvent.objects.exists()
    assert api_client.post("/api/auth/token/refresh/").status_code == 200


# ---------------------------------------------------------------- exports
@pytest.mark.django_db
def test_third_export_in_an_hour_raises_bulk_export(user_client, active_model):
    for _ in range(2):
        user_client.get("/api/predictions/export/")
    assert not SecurityEvent.objects.exists()
    user_client.get("/api/predictions/export/")
    assert SecurityEvent.objects.get().event_type == "DATA_EXPORT"


@pytest.mark.django_db
def test_single_oversized_export_raises_bulk_export(user_client, active_model):
    from conftest import HIGH_INPUT
    user_client.post("/api/predictions/", HIGH_INPUT, format="json")
    rule = DetectionRule.objects.get(code="BULK_EXPORT")
    rule.parameters = {"max_rows": 0}
    rule.save()
    user_client.get("/api/predictions/export/")
    assert "1 rows in one export" in SecurityEvent.objects.get().description


# ---------------------------------------------------------------- files (hooks used by Phase 11)
@pytest.mark.django_db
def test_denied_highly_confidential_access_is_critical_and_blocked(user, other_user):
    d = engine.on_denied_file_access(req(other_user), file=fake_file(user, "HIGHLY_CONFIDENTIAL"))
    assert d.triggered and d.blocked and d.alert_created
    assert (d.event.severity, d.event.action_taken, d.event.resource) == ("CRITICAL", "BLOCKED", "file:1")


@pytest.mark.django_db
def test_denied_confidential_access_is_high(user, other_user):
    d = engine.on_denied_file_access(req(other_user), file=fake_file(user, "CONFIDENTIAL"))
    assert d.event.severity == "HIGH"


@pytest.mark.django_db
def test_authorised_highly_confidential_download_is_audited_without_alert(user):
    d = engine.on_download(req(user), file=fake_file(user, "HIGHLY_CONFIDENTIAL"))
    assert d.event.event_type == "SENSITIVE_FILE_ACCESS" and d.event.severity == "LOW"
    assert not d.alert_created and not Alert.objects.exists() and d.event.action_taken == "LOGGED"


@pytest.mark.django_db
def test_excessive_downloads(user):
    for _ in range(10):
        record_activity("FILE_DOWNLOAD", user=user, description="download")
    d = engine.on_download(req(user), file=fake_file(user, "INTERNAL"))
    assert d.event.event_type == "SUSPICIOUS_DOWNLOAD" and d.alert_created


@pytest.mark.django_db
def test_download_block_only_when_configured(user):
    for _ in range(10):
        record_activity("FILE_DOWNLOAD", user=user, description="download")
    engine.on_download(req(user), file=fake_file(user, "INTERNAL"))
    assert engine.download_blocked(user) is False
    DetectionRule.objects.filter(code="EXCESSIVE_DOWNLOADS").update(parameters={"block_during_window": True})
    assert engine.download_blocked(user) is True


@pytest.mark.django_db
def test_rejected_upload_raises_immediately(user):
    d = engine.on_upload(req(user), rejected_reason="content is an executable disguised as .pdf")
    assert d.event.event_type == "SUSPICIOUS_UPLOAD" and d.blocked


# ---------------------------------------------------------------- robustness
@pytest.mark.django_db
def test_engine_errors_never_break_the_request(api_client, user, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("database hiccup")
    monkeypatch.setattr(engine, "get_rule", boom)
    res = fail_login(api_client)
    assert res.status_code == 401  # the login response is unaffected
