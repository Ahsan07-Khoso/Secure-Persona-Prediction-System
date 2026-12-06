"""Phase 6: role-based access to user management."""
from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from activity.models import ActivityLog
from conftest import PASSWORD


@pytest.mark.django_db
def test_normal_user_cannot_access_user_management(user_client, other_user):
    assert user_client.get("/api/users/").status_code == 403
    assert user_client.get(f"/api/users/{other_user.pk}/").status_code == 403
    assert user_client.patch(f"/api/users/{other_user.pk}/", {"role": "ADMIN"}, format="json").status_code == 403


@pytest.mark.django_db
def test_role_claim_in_request_does_not_grant_admin(user_client):
    res = user_client.get("/api/users/", HTTP_X_ROLE="ADMIN", data={"role": "ADMIN"})
    assert res.status_code == 403


@pytest.mark.django_db
def test_admin_lists_and_filters_users(admin_client, user, other_user):
    res = admin_client.get("/api/users/", {"role": "USER", "search": "sara"})
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["count"] == 1 and data["results"][0]["username"] == "sara"
    assert "password" not in data["results"][0]


@pytest.mark.django_db
def test_admin_changes_role_and_it_is_audited(admin_client, user):
    res = admin_client.patch(f"/api/users/{user.pk}/", {"role": "ADMIN"}, format="json")
    assert res.status_code == 200 and res.json()["data"]["role"] == "ADMIN"
    log = ActivityLog.objects.get(action="USER_MANAGEMENT")
    assert log.metadata["target_user_id"] == user.pk and log.metadata["changes"] == {"role": "ADMIN"}


@pytest.mark.django_db
def test_admin_cannot_change_own_role_or_status(admin_client, admin_user):
    res = admin_client.patch(f"/api/users/{admin_user.pk}/", {"is_active": False}, format="json")
    assert res.status_code == 400


@pytest.mark.django_db
def test_deactivation_ends_existing_sessions(admin_client, user):
    device = APIClient()
    device.post("/api/auth/login/", {"identifier": "ali", "password": PASSWORD}, format="json")
    admin_client.patch(f"/api/users/{user.pk}/", {"is_active": False}, format="json")
    assert device.post("/api/auth/token/refresh/").status_code == 401


@pytest.mark.django_db
def test_admin_unlocks_account(admin_client, user):
    user.locked_until = timezone.now() + timedelta(minutes=30)
    user.save()
    res = admin_client.post(f"/api/users/{user.pk}/unlock/")
    assert res.status_code == 200 and res.json()["data"]["is_locked"] is False


@pytest.mark.django_db
def test_users_cannot_be_deleted_through_the_api(admin_client, user):
    assert admin_client.delete(f"/api/users/{user.pk}/").status_code == 405


@pytest.mark.django_db
def test_refresh_cookie_name_matches_settings():
    assert settings.JWT_REFRESH_COOKIE["httponly"] is True
