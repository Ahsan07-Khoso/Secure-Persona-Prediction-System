"""
Base settings shared by every environment.

Secrets and environment-specific values are read from environment variables / a .env file
(see backend/.env.example). Nothing secret is hard-coded here.
"""
import os
from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    FRONTEND_URL=(str, "http://localhost:5173"),
    TRUSTED_PROXY_COUNT=(int, 0),
    JWT_ACCESS_MINUTES=(int, 15),
    JWT_REFRESH_DAYS=(int, 7),
    FILE_UPLOAD_MAX_MB=(int, 10),
    REQUIRE_EMAIL_VERIFICATION=(bool, True),
    ENCRYPT_FILES=(bool, True),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")
# Render sets RENDER_EXTERNAL_HOSTNAME (app-name.onrender.com); accept it automatically.
if env("RENDER_EXTERNAL_HOSTNAME", default="") and env("RENDER_EXTERNAL_HOSTNAME") not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(env("RENDER_EXTERNAL_HOSTNAME"))
FRONTEND_URL = env("FRONTEND_URL")

# ------------------------------------------------------------------ apps
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    "corsheaders",
]
LOCAL_APPS = [
    "common",
    "organizations",
    "accounts",
    "personas",
    "ml_models",
    "predictions",
    "activity",
    "data_protection",
    "alerts",
    "files",
    "dashboard",
    "recommendations",
    "notifications",
    "assistant",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "common.health.LivenessMiddleware",  # /healthz for load balancers: before host/HTTPS checks
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "activity.middleware.UnauthorizedRequestMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ------------------------------------------------------------------ database
# DB_ENGINE=mysql (default) uses the DB_* settings; DB_ENGINE=sqlite is a local development fallback.
# DATABASE_URL (mysql://user:pass@host:port/name), if set, overrides DB_* - convenient on hosting platforms.
DB_ENGINE = env("DB_ENGINE", default="mysql")
if DB_ENGINE == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
else:
    if env("DATABASE_URL", default=""):
        _db = env.db("DATABASE_URL")
    else:
        _db = {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("DB_NAME"),
            "USER": env("DB_USER"),
            "PASSWORD": env("DB_PASSWORD"),
            "HOST": env("DB_HOST", default="127.0.0.1"),
            "PORT": env("DB_PORT", default="3306"),
        }
    _db.setdefault("OPTIONS", {})
    # Aiven/PlanetScale URLs end in ?ssl-mode=REQUIRED; mysqlclient spells that option ssl_mode.
    for _key in ("ssl-mode", "sslmode"):
        if _key in _db["OPTIONS"]:
            _db["OPTIONS"]["ssl_mode"] = str(_db["OPTIONS"].pop(_key)).upper()
    _db["OPTIONS"].update({"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"})
    # Hosted MySQL (e.g. Aiven) requires TLS. DB_SSL_CA is the path to the provider's CA certificate.
    # On platforms without files (Render, Railway) paste the certificate itself into DB_SSL_CA_PEM.
    if env("DB_SSL_CA_PEM", default="") and not env("DB_SSL_CA", default=""):
        import tempfile

        _ca = Path(tempfile.gettempdir()) / "db-ca.pem"
        _ca.write_text(env("DB_SSL_CA_PEM").replace("\\n", "\n"))
        os.environ["DB_SSL_CA"] = str(_ca)
    if env("DB_SSL_CA", default=""):
        _db["OPTIONS"]["ssl"] = {"ca": env("DB_SSL_CA")}
    elif env.bool("DB_SSL_REQUIRED", default=False):
        _db["OPTIONS"]["ssl_mode"] = "REQUIRED"
    _db["CONN_MAX_AGE"] = 60
    _db["CONN_HEALTH_CHECKS"] = True  # hosted databases drop idle connections
    DATABASES = {"default": _db}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------ passwords
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ------------------------------------------------------------------ i18n / static
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Karachi"
USE_I18N = True
USE_TZ = True  # stored in UTC, displayed in local time
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ------------------------------------------------------------------ DRF
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["common.renderers.EnvelopeJSONRenderer"],
    # "?format=" is a normal query parameter here (e.g. /api/security/report/?format=pdf), not DRF's
    # renderer override, which would answer 404 for formats that have no renderer.
    "URL_FORMAT_OVERRIDE": None,
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    # JWT + a check that the token's session hasn't been revoked (accounts/authentication.py).
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.authentication.SessionAwareJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    # Rate limits key anonymous clients by IP; behind Nginx, trust exactly TRUSTED_PROXY_COUNT hops.
    "NUM_PROXIES": env("TRUSTED_PROXY_COUNT") or None,
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "600/min",
        "login": "10/min",
        "register": "5/min",
        "upload": "30/hour",
        "predict": "60/min",
        "email": "10/hour",        # resend verification / password reset, per IP
        "mfa": "10/min",
        "assistant": "40/min",
        "social": "30/min",
        "share": "60/hour",        # file shares sent, per user
        "reveal": "10/min",        # password-protected persona view
        "org_signup": "5/hour",    # new company registrations, per IP
        "invite_lookup": "30/min",
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env("JWT_ACCESS_MINUTES")),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env("JWT_REFRESH_DAYS")),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    # A blank JWT_SIGNING_KEY in .env falls back to SECRET_KEY instead of signing with "".
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default="") or SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
}
# Refresh token cookie (Decision D8)
JWT_REFRESH_COOKIE = {
    "name": "spp_refresh",
    "path": "/api/auth/",
    "httponly": True,
    "samesite": "Strict",
    "secure": not DEBUG,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Secure Persona Prediction and Data Leakage Prevention API",
    "DESCRIPTION": "REST API for persona prediction, activity monitoring, DLP, alerts and protected files.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

# ------------------------------------------------------------------ CORS
CORS_ALLOWED_ORIGINS = [FRONTEND_URL]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = [FRONTEND_URL]

# ------------------------------------------------------------------ security headers
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

# ------------------------------------------------------------------ project-specific
TRUSTED_PROXY_COUNT = env("TRUSTED_PROXY_COUNT")

# Django's own admin site has a separate login that bypasses the app's lockout rule and
# audit trail, so it is off in production unless explicitly enabled (the React admin panel is
# the supported interface).
ENABLE_DJANGO_ADMIN = env.bool("ENABLE_DJANGO_ADMIN", default=True)

# Protected files live OUTSIDE any publicly served directory (Phase 11).
PROTECTED_FILES_ROOT = Path(env("PROTECTED_FILES_ROOT", default=str(BASE_DIR / "private_storage")))
FILE_UPLOAD_MAX_BYTES = env("FILE_UPLOAD_MAX_MB") * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = FILE_UPLOAD_MAX_BYTES
ALLOWED_UPLOAD_EXTENSIONS = [".pdf", ".docx", ".xlsx", ".csv", ".txt", ".png", ".jpg", ".jpeg"]

# Machine learning (Phases 7-8, docs/ML_DATA_SPEC.md)
ML_ROOT = BASE_DIR / "ml_models"
ML_SAVED_MODELS_DIR = ML_ROOT / "saved_models"
ML_DATASET_PROFILES_DIR = ML_ROOT / "configs" / "dataset_profiles"
ML_RAW_DATA_DIR = ML_ROOT / "data" / "raw"

# Hard ceiling for CSV exports (the BULK_EXPORT detection rule alerts well below this).
EXPORT_MAX_ROWS = env.int("EXPORT_MAX_ROWS", default=10000)

# ------------------------------------------------------------------ logging (secrets redacted)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "common.logging.RedactSecretsFilter"}},
    "formatters": {"standard": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard", "filters": ["redact"]},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}

# ------------------------------------------------------------------ email
# EMAIL_PROVIDER: console (prints emails in the terminal - development), smtp (e.g. Gmail with an
# App Password) or brevo (HTTPS API; use this on hosts that block SMTP ports, such as Render's free tier).
EMAIL_PROVIDER = env("EMAIL_PROVIDER", default="console")
EMAIL_BACKEND = {
    "console": "django.core.mail.backends.console.EmailBackend",
    "smtp": "django.core.mail.backends.smtp.EmailBackend",
    "brevo": "notifications.backends.BrevoEmailBackend",
    "locmem": "django.core.mail.backends.locmem.EmailBackend",
}.get(EMAIL_PROVIDER, "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
# Port 465 uses SSL from the first byte instead of STARTTLS: set EMAIL_PORT=465, EMAIL_USE_SSL=True,
# EMAIL_USE_TLS=False (useful when a network or antivirus interferes with port 587).
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
if EMAIL_USE_SSL:
    EMAIL_USE_TLS = False
EMAIL_TIMEOUT = 15
BREVO_API_KEY = env("BREVO_API_KEY", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Secure Persona <no-reply@localhost>")
# Send emails on a background thread after the database transaction commits, so a slow mail
# server never slows down sign-up or an API request.
EMAIL_ASYNC = env.bool("EMAIL_ASYNC", default=True)

# Accounts must confirm their email address before they can sign in.
REQUIRE_EMAIL_VERIFICATION = env("REQUIRE_EMAIL_VERIFICATION")
EMAIL_VERIFICATION_HOURS = env.int("EMAIL_VERIFICATION_HOURS", default=24)
PASSWORD_RESET_TIMEOUT = env.int("PASSWORD_RESET_MINUTES", default=60) * 60  # Django setting, in seconds
# Email administrators about security alerts at or above this severity (LOW, MEDIUM, HIGH, CRITICAL).
ALERT_EMAIL_MIN_SEVERITY = env("ALERT_EMAIL_MIN_SEVERITY", default="HIGH")
ALERT_EMAIL_EXTRA_RECIPIENTS = env.list("ALERT_EMAIL_EXTRA_RECIPIENTS", default=[])
ALERT_EMAIL_MAX_PER_HOUR = env.int("ALERT_EMAIL_MAX_PER_HOUR", default=30)  # protects the mailbox during an attack
NEW_LOGIN_EMAIL = env.bool("NEW_LOGIN_EMAIL", default=True)  # "new sign-in to your account" notices

# ------------------------------------------------------------------ social sign-in (OAuth 2.0)
# A provider's button appears only when both its client ID and secret are set.
SOCIAL_AUTH = {
    "google": {"client_id": env("GOOGLE_CLIENT_ID", default=""), "client_secret": env("GOOGLE_CLIENT_SECRET", default="")},
    "facebook": {"client_id": env("FACEBOOK_CLIENT_ID", default=""), "client_secret": env("FACEBOOK_CLIENT_SECRET", default="")},
    "github": {"client_id": env("GITHUB_CLIENT_ID", default=""), "client_secret": env("GITHUB_CLIENT_SECRET", default="")},
}
FACEBOOK_GRAPH_VERSION = env("FACEBOOK_GRAPH_VERSION", default="v26.0")
# Public base URL used in OAuth redirect URIs: <base>/api/auth/social/<provider>/callback/
SOCIAL_REDIRECT_BASE = env("SOCIAL_REDIRECT_BASE", default=FRONTEND_URL).rstrip("/")

# ------------------------------------------------------------------ encryption at rest
# 32-byte master key, base64-encoded. Generate one with:  python manage.py generate_encryption_key
# Without it, development derives a key from SECRET_KEY; production refuses to start.
FILE_ENCRYPTION_KEY = env("FILE_ENCRYPTION_KEY", default="")
ENCRYPT_FILES = env("ENCRYPT_FILES")

# ------------------------------------------------------------------ two-factor authentication
MFA_ISSUER = env("MFA_ISSUER", default="Secure Persona")

# ------------------------------------------------------------------ single-service deployment
# When SERVE_FRONTEND is on, Django also serves the built React app (frontend/dist) so the whole
# system runs as one web service on one domain (used by the Docker image / Render deployment).
SERVE_FRONTEND = env.bool("SERVE_FRONTEND", default=False)
FRONTEND_DIST = Path(env("FRONTEND_DIST", default=str(BASE_DIR.parent / "frontend" / "dist")))

# ------------------------------------------------------------------ multi-company (SaaS)
# True: self-registration must come with a company invite code/link or a company email domain that the
# company has enabled. False: people may sign up without a company (single-company installs, tests).
SIGNUP_REQUIRES_ORGANIZATION = env.bool("SIGNUP_REQUIRES_ORGANIZATION", default=True)
# Anyone may register a new company (self-service SaaS). False: only platform operators create companies.
ALLOW_ORGANIZATION_SIGNUP = env.bool("ALLOW_ORGANIZATION_SIGNUP", default=True)
INVITATION_DAYS = env.int("INVITATION_DAYS", default=7)
