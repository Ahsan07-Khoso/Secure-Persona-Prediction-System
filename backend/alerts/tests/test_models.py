import pytest

from alerts.models import Alert


@pytest.mark.django_db
def test_new_alert_is_open(user):
    alert = Alert.objects.create(user=user, alert_type="SUSPICIOUS_DOWNLOAD", title="Many downloads",
                                 message="12 downloads in 5 minutes", severity="HIGH")
    assert alert.status == "NEW" and alert.is_open
