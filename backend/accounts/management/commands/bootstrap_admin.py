"""
Create the first administrator from environment variables, if it doesn't exist yet.

Used by the container entrypoint so a fresh cloud deployment has an admin without an interactive
shell. Idempotent: an existing account is never modified (its password is never overwritten).

    ADMIN_USERNAME=admin ADMIN_EMAIL=you@example.com ADMIN_PASSWORD=... python manage.py bootstrap_admin
"""
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the first admin from ADMIN_USERNAME / ADMIN_EMAIL / ADMIN_PASSWORD (skipped if it exists)."

    def handle(self, *args, **options):
        username = os.environ.get("ADMIN_USERNAME", "").strip()
        email = os.environ.get("ADMIN_EMAIL", "").strip()
        password = os.environ.get("ADMIN_PASSWORD", "")
        if not (username and email and password):
            self.stdout.write("bootstrap_admin: ADMIN_USERNAME/ADMIN_EMAIL/ADMIN_PASSWORD not all set; skipped.")
            return
        User = get_user_model()
        if User.objects.filter(username__iexact=username).exists() or User.objects.filter(email__iexact=email).exists():
            self.stdout.write(f"bootstrap_admin: '{username}' already exists; left unchanged.")
            return
        user = User(username=username, email=email)
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError("ADMIN_PASSWORD is too weak: " + " ".join(exc.messages)) from exc
        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"bootstrap_admin: created administrator '{username}'."))
