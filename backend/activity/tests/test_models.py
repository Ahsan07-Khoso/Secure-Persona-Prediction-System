import pytest

from activity.models import ActivityLog
from common.choices import ActivityAction, ActivitySeverity


@pytest.mark.django_db
def test_metadata_is_redacted_before_saving(user):
    log = ActivityLog.objects.create(user=user, action=ActivityAction.LOGIN, description="Signed in",
                                     metadata={"password": "hunter2", "refresh": "tok", "browser": "Firefox"})
    log.refresh_from_db()
    assert log.metadata == {"password": "***", "refresh": "***", "browser": "Firefox"}


@pytest.mark.django_db
def test_logs_are_append_only(user):
    log = ActivityLog.objects.create(user=user, action=ActivityAction.LOGIN, description="Signed in")
    log.description = "tampered"
    with pytest.raises(PermissionError):
        log.save()
    with pytest.raises(PermissionError):
        log.delete()


@pytest.mark.django_db
def test_severity_can_be_raised_by_the_engine(user):
    log = ActivityLog.objects.create(user=user, action=ActivityAction.FILE_DOWNLOAD, description="Downloaded")
    ActivityLog.objects.filter(pk=log.pk).update(severity=ActivitySeverity.HIGH)
    log.refresh_from_db()
    assert log.severity == ActivitySeverity.HIGH


@pytest.mark.django_db
def test_log_survives_user_deletion(user):
    log = ActivityLog.objects.create(user=user, action=ActivityAction.LOGIN, description="Signed in")
    user.delete()
    log.refresh_from_db()
    assert log.user is None
