"""
Diagnose email delivery step by step and explain the cause of a failure in plain words.

    python manage.py check_email                     # check the configuration and the SMTP login
    python manage.py check_email --to you@gmail.com  # ...and send a real test message through the app

The password is never printed: only its length and first/last two characters, which is enough to
spot a placeholder, quotes or stray spaces.
"""
import smtplib
import socket
import ssl

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


def _mask(secret: str) -> str:
    if not secret:
        return "(empty)"
    return f"{len(secret)} characters, {secret[:2]}…{secret[-2:]}"


class Command(BaseCommand):
    help = "Check the email settings and the SMTP/Brevo connection, and explain any failure."

    def add_arguments(self, parser):
        parser.add_argument("--to", help="Also send a real test email through the app to this address.")

    def handle(self, *args, **opts):
        provider = getattr(settings, "EMAIL_PROVIDER", "console")
        self.stdout.write(f"EMAIL_PROVIDER     : {provider}")
        self.stdout.write(f"DEFAULT_FROM_EMAIL : {settings.DEFAULT_FROM_EMAIL}")
        self.stdout.write(f"EMAIL_ASYNC        : {getattr(settings, 'EMAIL_ASYNC', True)}")
        self.stdout.write(f"FRONTEND_URL       : {settings.FRONTEND_URL}  (links in emails point here)")

        if provider == "console":
            self.stdout.write(self.style.WARNING(
                "Console mode: emails are PRINTED in the runserver terminal, not sent. "
                "Set EMAIL_PROVIDER=smtp (Gmail) or brevo in backend/.env and restart runserver."))
            return
        if provider == "brevo":
            key = getattr(settings, "BREVO_API_KEY", "")
            self.stdout.write(f"BREVO_API_KEY      : {_mask(key)}")
            if not key:
                raise CommandError("BREVO_API_KEY is empty.")
        else:
            self._check_smtp()

        if opts.get("to"):
            self._send_test(opts["to"])

    # ------------------------------------------------------------------ SMTP
    def _check_smtp(self):
        host, port = settings.EMAIL_HOST, settings.EMAIL_PORT
        user, password = settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD
        use_ssl = getattr(settings, "EMAIL_USE_SSL", False)
        self.stdout.write(f"EMAIL_HOST / PORT  : {host}:{port}  (TLS={settings.EMAIL_USE_TLS}, SSL={use_ssl})")
        self.stdout.write(f"EMAIL_HOST_USER    : {user or '(empty)'}")
        self.stdout.write(f"EMAIL_HOST_PASSWORD: {_mask(password)}")

        problems = []
        if not user:
            problems.append("EMAIL_HOST_USER is empty.")
        if not password:
            problems.append("EMAIL_HOST_PASSWORD is empty.")
        if "PASTE" in password.upper() or "YOUR" in password.upper():
            problems.append("EMAIL_HOST_PASSWORD is still the placeholder text, not a real App Password.")
        if password != password.strip() or password[:1] in "\"'":
            problems.append("EMAIL_HOST_PASSWORD has spaces or quotes around it. Remove them.")
        if "gmail" in host and len(password.replace(" ", "")) != 16:
            problems.append("A Gmail App Password has exactly 16 letters. This one doesn't: create a new one at "
                            "https://myaccount.google.com/apppasswords")
        if "gmail" in host and user and user.lower() not in settings.DEFAULT_FROM_EMAIL.lower():
            self.stdout.write(self.style.WARNING(
                f"! DEFAULT_FROM_EMAIL should contain {user}; Gmail replaces other sender addresses and some "
                "providers send such mail to Spam."))
        if problems:
            for p in problems:
                self.stdout.write(self.style.ERROR(f"✗ {p}"))
            raise CommandError("Fix backend/.env, then restart runserver and run this command again.")

        self.stdout.write("1/3 Connecting…")
        try:
            conn = (smtplib.SMTP_SSL(host, port, timeout=20, context=ssl.create_default_context()) if use_ssl
                    else smtplib.SMTP(host, port, timeout=20))
        except (socket.timeout, TimeoutError):
            raise CommandError(f"Timed out reaching {host}:{port}. Your network or firewall blocks this port. "
                               "Try a mobile hotspot, or port 465 with EMAIL_USE_SSL=True and EMAIL_USE_TLS=False.")
        except OSError as exc:
            raise CommandError(f"Can't reach {host}:{port}: {exc}. Check the internet connection and EMAIL_HOST.")
        try:
            conn.ehlo()
            if settings.EMAIL_USE_TLS and not use_ssl:
                self.stdout.write("2/3 Starting encryption (STARTTLS)…")
                conn.starttls(context=ssl.create_default_context())
                conn.ehlo()
            self.stdout.write("3/3 Logging in…")
            conn.login(user, password)
        except smtplib.SMTPAuthenticationError as exc:
            raise CommandError(f"Login rejected ({exc.smtp_code}): the App Password is wrong or was deleted, or it was "
                               f"created for a different Google account than {user}. Create a new App Password and "
                               "paste it into EMAIL_HOST_PASSWORD (16 letters, no spaces).")
        except smtplib.SMTPServerDisconnected:
            raise CommandError(
                "The connection was closed during login. Usual causes, most likely first:\n"
                "  1. An antivirus 'Mail Shield' / 'Email protection' (Avast, AVG, Kaspersky, ESET) intercepts port 587:"
                " turn it off and try again.\n"
                "  2. Gmail is temporarily blocking logins after many failed attempts (e.g. with a wrong password):"
                " wait 10-15 minutes.\n"
                "  3. The network blocks mail traffic: try a mobile hotspot, or port 465 "
                "(EMAIL_PORT=465, EMAIL_USE_SSL=True, EMAIL_USE_TLS=False).")
        except ssl.SSLError as exc:
            raise CommandError(f"Encryption failed ({exc}). Often an antivirus inspecting TLS traffic: disable its mail/web shield.")
        finally:
            try:
                conn.quit()
            except Exception:  # noqa: BLE001
                pass
        self.stdout.write(self.style.SUCCESS("✓ SMTP login OK: the server accepts these credentials."))

    # ------------------------------------------------------------------ real message through the app
    def _send_test(self, to: str):
        from notifications.models import EmailKind, EmailLog
        from notifications.services import send_email

        from django.test import override_settings

        with override_settings(EMAIL_ASYNC=False):  # send now, so the result is known before the command exits
            log = send_email(EmailKind.SECURITY_NOTICE, to, "Secure Persona: email delivery test", "security_notice",
                             {"user": {"first_name": "there", "username": "there"}, "title": "Email delivery works",
                              "lines": ["This test was sent by `python manage.py check_email`.",
                                        "Verification, password reset and alert emails use the same settings."]})
        log.refresh_from_db()
        if log.status == "SENT":
            self.stdout.write(self.style.SUCCESS(f"✓ Test email sent to {to}. Check the inbox and the Spam folder."))
        else:
            raise CommandError(f"Sending failed: {EmailLog.objects.get(pk=log.pk).error or log.status}")
