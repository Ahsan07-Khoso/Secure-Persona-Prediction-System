import pytest
from django.core.management import CommandError, call_command

from alerts.models import Alert
from data_protection.models import SecurityEvent


@pytest.mark.django_db
def test_seed_demo_builds_real_scenarios(active_model, settings, tmp_path):
    settings.PROTECTED_FILES_ROOT = tmp_path
    call_command("seed_demo", password="Demo!Pass-2026", verbosity=0)
    types = set(SecurityEvent.objects.values_list("event_type", flat=True))
    assert {"MULTIPLE_FAILED_ATTEMPTS", "UNAUTHORIZED_ACCESS", "DATA_EXPORT", "SUSPICIOUS_DOWNLOAD", "SUSPICIOUS_UPLOAD"} <= types
    assert Alert.objects.filter(status="RESOLVED").count() == 1
    from django.contrib.auth import get_user_model
    assert get_user_model().objects.get(username="sana").is_locked

    with pytest.raises(CommandError):
        call_command("seed_demo", password="Demo!Pass-2026", verbosity=0)   # refuses to duplicate
    call_command("seed_demo", password="Demo!Pass-2026", reset=True, verbosity=0)  # --reset works


@pytest.mark.django_db
def test_seed_demo_requires_a_strong_password(active_model):
    with pytest.raises(CommandError):
        call_command("seed_demo", password="123", verbosity=0)
