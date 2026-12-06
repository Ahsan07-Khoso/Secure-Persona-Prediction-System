"""`manage.py check_email` explains delivery failures without ever printing the password."""
import smtplib
from io import StringIO
from unittest import mock

import pytest
from django.core.management import CommandError, call_command

SECRET = "abcdefghijklmnop"


@pytest.fixture
def smtp_settings(settings):
    settings.EMAIL_PROVIDER = "smtp"
    settings.EMAIL_HOST = "smtp.gmail.com"
    settings.EMAIL_PORT = 587
    settings.EMAIL_USE_TLS = True
    settings.EMAIL_USE_SSL = False
    settings.EMAIL_HOST_USER = "sender@gmail.com"
    settings.EMAIL_HOST_PASSWORD = SECRET
    settings.DEFAULT_FROM_EMAIL = "Secure Persona <sender@gmail.com>"
    return settings


def run():
    out = StringIO()
    call_command("check_email", stdout=out)
    return out.getvalue()


def test_console_mode_says_emails_are_only_printed(settings):
    settings.EMAIL_PROVIDER = "console"
    assert "PRINTED" in run()


def test_successful_login_and_password_is_masked(smtp_settings):
    with mock.patch("smtplib.SMTP") as smtp:
        output = run()
    smtp.return_value.login.assert_called_once_with("sender@gmail.com", SECRET)
    assert "SMTP login OK" in output
    assert SECRET not in output and "16 characters" in output


def test_placeholder_password_is_reported_without_connecting(smtp_settings):
    smtp_settings.EMAIL_HOST_PASSWORD = "PASTE_YOUR_APP_PASSWORD"
    with mock.patch("smtplib.SMTP") as smtp, pytest.raises(CommandError):
        run()
    smtp.assert_not_called()


def test_rejected_login_is_explained(smtp_settings):
    with mock.patch("smtplib.SMTP") as smtp:
        smtp.return_value.login.side_effect = smtplib.SMTPAuthenticationError(535, b"not accepted")
        with pytest.raises(CommandError, match="App Password is wrong"):
            run()


def test_disconnect_during_login_points_to_antivirus_or_network(smtp_settings):
    with mock.patch("smtplib.SMTP") as smtp:
        smtp.return_value.login.side_effect = smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
        with pytest.raises(CommandError, match="closed during login") as info:
            run()
    assert "antivirus" in str(info.value) and SECRET not in str(info.value)
