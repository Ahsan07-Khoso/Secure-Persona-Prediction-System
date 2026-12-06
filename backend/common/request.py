"""Helpers for reading client information safely."""
from django.conf import settings


def get_client_ip(request) -> str | None:
    """
    REMOTE_ADDR by default. X-Forwarded-For is trusted only when TRUSTED_PROXY_COUNT > 0,
    and then we take the address added by the outermost trusted proxy, so a client cannot
    spoof its IP by sending the header itself.
    """
    trusted = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    if trusted > 0:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= trusted:
            return parts[-trusted]
    return request.META.get("REMOTE_ADDR") or None


def get_user_agent(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:512]
