"""Production settings. DEBUG is forced off and HTTPS protections are enabled."""
from .base import *  # noqa: F401,F403
from .base import JWT_REFRESH_COOKIE, SPECTACULAR_SETTINGS, env

DEBUG = False
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
JWT_REFRESH_COOKIE["secure"] = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
ENABLE_DJANGO_ADMIN = env.bool("ENABLE_DJANGO_ADMIN", default=False)
# API documentation is admin-only in production (public in development).
SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"] = ["common.permissions.IsAdmin"]
SPECTACULAR_SETTINGS["SERVE_AUTHENTICATION"] = ["rest_framework_simplejwt.authentication.JWTAuthentication"]

# ------------------------------------------------------------------ hard requirements in production
from django.core.exceptions import ImproperlyConfigured  # noqa: E402

from .base import ENCRYPT_FILES, FILE_ENCRYPTION_KEY, MIDDLEWARE, SERVE_FRONTEND  # noqa: E402

if ENCRYPT_FILES and not FILE_ENCRYPTION_KEY:
    raise ImproperlyConfigured("Set FILE_ENCRYPTION_KEY (python manage.py generate_encryption_key) before running in production.")

# Single-service deployment: serve the built React app's static assets efficiently with WhiteNoise.
if SERVE_FRONTEND:
    try:
        import whitenoise  # noqa: F401
    except ImportError as exc:  # pragma: no cover
        raise ImproperlyConfigured("SERVE_FRONTEND needs the 'whitenoise' package (pip install whitenoise).") from exc
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
    MIDDLEWARE.insert(2, "common.spa.SecurityHeadersMiddleware")
    from .base import FRONTEND_DIST  # noqa: E402

    WHITENOISE_ROOT = FRONTEND_DIST          # serves /assets/*, /theme-init.js, /shield.svg ...
    WHITENOISE_MAX_AGE = 3600  # 1 hour (theme-init.js and shield.svg are not content-hashed)
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
