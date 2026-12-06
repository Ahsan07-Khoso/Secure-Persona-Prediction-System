import pytest

from accounts.models import Role, User


@pytest.mark.django_db
def test_password_is_hashed_never_plaintext():
    user = User.objects.create_user("alice", "Alice@Example.com", "S3cure!pass")
    assert user.password != "S3cure!pass"
    assert user.password.startswith(("pbkdf2_", "md5$"))  # md5 only in fast test settings
    assert user.check_password("S3cure!pass")


@pytest.mark.django_db
def test_email_normalised_and_default_role():
    user = User.objects.create_user("bob", "  Bob@Example.COM ", "S3cure!pass")
    assert user.email == "bob@example.com"
    assert user.role == Role.USER and not user.is_staff and not user.is_admin


@pytest.mark.django_db
def test_superuser_is_admin_role():
    admin = User.objects.create_superuser("root", "root@example.com", "S3cure!pass")
    assert admin.role == Role.ADMIN and admin.is_staff and admin.is_admin
