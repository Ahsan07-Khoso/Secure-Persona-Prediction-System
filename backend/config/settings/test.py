"""
Test settings: in-memory SQLite so the suite runs anywhere without a MySQL server.
Migrations are still verified against MySQL separately (see README, Phase gates).
"""
import os

os.environ.setdefault("SECRET_KEY", "test-only-not-secret")
os.environ.setdefault("DB_NAME", "unused")
os.environ.setdefault("DB_USER", "unused")
os.environ.setdefault("DB_PASSWORD", "unused")

from .base import *  # noqa: E402,F401,F403
from .base import BASE_DIR  # noqa: E402

DEBUG = False
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # speed only; never in prod
PROTECTED_FILES_ROOT = BASE_DIR / ".test_private_storage"
REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] = []  # noqa: F405  (throttling tested explicitly)

# Scoped throttles (login/register) stay active in tests; raise their limits so the suite
# never hits them by accident. Throttling itself is covered by DRF's own tests.
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {**REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],  # noqa: F405
                                            "login": "10000/min", "register": "10000/min", "predict": "10000/min", "upload": "10000/min"}

# Email: captured in memory (django.core.mail.outbox) and sent synchronously so tests can inspect it.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
EMAIL_ASYNC = False
DEFAULT_FROM_EMAIL = "Secure Persona <no-reply@test.local>"
FRONTEND_URL = "http://testserver.local"
SOCIAL_REDIRECT_BASE = "http://testserver.local"
FILE_ENCRYPTION_KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="  # test-only fixed key
ENCRYPT_FILES = True
REQUIRE_EMAIL_VERIFICATION = True
NEW_LOGIN_EMAIL = True
SOCIAL_AUTH = {p: {"client_id": "", "client_secret": ""} for p in ("google", "facebook", "github")}
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].update({"email": "10000/min", "mfa": "10000/min",  # noqa: F405
                                                 "assistant": "10000/min", "social": "10000/min"})
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].update({"share": "10000/min", "reveal": "10000/min",  # noqa: F405
                                                 "org_signup": "10000/min", "invite_lookup": "10000/min"})
# Most tests use organisation-less users (one implicit tenant); tenancy tests create organisations.
SIGNUP_REQUIRES_ORGANIZATION = False
