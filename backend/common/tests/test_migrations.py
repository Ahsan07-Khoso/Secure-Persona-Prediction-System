import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_no_model_changes_without_migrations():
    """Fails if someone edits a model but forgets `python manage.py makemigrations`."""
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)
