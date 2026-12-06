"""
JWT issuing, sessions and revocation.

- The access token (15 min) is returned in the response body and kept in browser memory.
- The refresh token (7 days) is only ever sent as an HttpOnly, SameSite=Strict cookie scoped to
  /api/auth/, so JavaScript can't read it and other sites can't make the browser send it.
- Refresh tokens rotate on every use; the old one is blacklisted (SimpleJWT token_blacklist).
- Every sign-in creates a UserSession whose id (`sid`) is embedded in both tokens. Rotation keeps
  the same sid, so one device = one session in the "Active sessions" list. Revoking a session
  blacklists its refresh token and makes its access tokens fail at once (accounts/authentication.py).
"""
import uuid

from django.conf import settings
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from common.request import get_client_ip, get_user_agent

SID_CLAIM = "sid"


def issue_tokens(user, *, request=None, method: str = "password", sid: str | None = None) -> tuple[str, str]:
    """Return (access, refresh). Creates a new session, or continues `sid` when rotating."""
    from .models import UserSession

    refresh = RefreshToken.for_user(user)
    now = timezone.now()
    session = UserSession.objects.filter(sid=sid, user=user, revoked_at__isnull=True).first() if sid else None
    if session is None:
        session = UserSession.objects.create(
            user=user, sid=uuid.uuid4().hex, method=method,
            ip_address=get_client_ip(request) if request is not None else None,
            user_agent=(get_user_agent(request) if request is not None else "")[:255],
        )
    refresh[SID_CLAIM] = session.sid  # copied into the access token as well
    session.refresh_jti = str(refresh["jti"])
    session.last_seen_at = now
    if request is not None:
        session.ip_address = get_client_ip(request) or session.ip_address
    session.save(update_fields=["refresh_jti", "last_seen_at", "ip_address"])
    return str(refresh.access_token), str(refresh)


def set_refresh_cookie(response, refresh: str) -> None:
    cfg = settings.JWT_REFRESH_COOKIE
    response.set_cookie(
        cfg["name"], refresh,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=cfg["path"], httponly=cfg["httponly"], samesite=cfg["samesite"], secure=cfg["secure"],
    )


def clear_refresh_cookie(response) -> None:
    cfg = settings.JWT_REFRESH_COOKIE
    response.delete_cookie(cfg["name"], path=cfg["path"], samesite=cfg["samesite"])


def read_refresh_cookie(request) -> str | None:
    return request.COOKIES.get(settings.JWT_REFRESH_COOKIE["name"]) or None


def revoke_session(session) -> None:
    """Sign out one device: blacklist its current refresh token and mark the session revoked."""
    if session.revoked_at is not None:
        return
    token = OutstandingToken.objects.filter(jti=session.refresh_jti).first() if session.refresh_jti else None
    if token is not None:
        BlacklistedToken.objects.get_or_create(token=token)
    session.revoked_at = timezone.now()
    session.save(update_fields=["revoked_at"])


def revoke_all_refresh_tokens(user, *, except_sid: str | None = None) -> int:
    """Blacklist every outstanding refresh token of a user and revoke their sessions (signs out everywhere)."""
    from .models import UserSession

    keep_jti = None
    if except_sid:
        keep = UserSession.objects.filter(sid=except_sid, user=user).first()
        keep_jti = keep.refresh_jti if keep else None
    revoked = 0
    for token in OutstandingToken.objects.filter(user=user):
        if keep_jti and token.jti == keep_jti:
            continue
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        revoked += int(created)
    sessions = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    if except_sid:
        sessions = sessions.exclude(sid=except_sid)
    sessions.update(revoked_at=timezone.now())
    return revoked
