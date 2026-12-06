import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_health_endpoint_reports_database_up(client):
    response = client.get(reverse("health"))
    assert response.status_code == 200
    assert response.json()["data"]["database"] == "up"


@pytest.mark.django_db
def test_openapi_schema_is_generated(client):
    assert client.get(reverse("schema")).status_code == 200


@pytest.mark.django_db
def test_api_requires_authentication_by_default(client, settings):
    from rest_framework.permissions import IsAuthenticated  # noqa: F401
    assert settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"] == [
        "rest_framework.permissions.IsAuthenticated"
    ]


def test_liveness_probe_skips_host_validation(client):
    # Platform probes use an internal address that is not in ALLOWED_HOSTS.
    response = client.get("/healthz", HTTP_HOST="10.0.0.7:10000")
    assert response.status_code == 200
    assert response.content == b"ok"


@pytest.mark.django_db
def test_bootstrap_admin_is_idempotent(monkeypatch):
    from django.core.management import call_command

    from accounts.models import User

    monkeypatch.setenv("ADMIN_USERNAME", "rootadmin")
    monkeypatch.setenv("ADMIN_EMAIL", "root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "Sturdy-Passphrase-42")
    call_command("bootstrap_admin")
    admin = User.objects.get(username="rootadmin")
    assert admin.role == "ADMIN" and admin.is_superuser and admin.email_verified
    monkeypatch.setenv("ADMIN_PASSWORD", "Different-Passphrase-99")
    call_command("bootstrap_admin")  # second start: unchanged, no error
    admin.refresh_from_db()
    assert admin.check_password("Sturdy-Passphrase-42")
    assert User.objects.filter(username="rootadmin").count() == 1
