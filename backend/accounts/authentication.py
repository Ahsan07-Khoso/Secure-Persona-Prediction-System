"""
JWT authentication that also honours revoked sessions and the organisation's policy.

Plain JWTs stay valid until they expire. Here every access token carries the id of the session
that issued it; if that session has been revoked (the user clicked "Sign out" on that device, an
admin deactivated the account, or a stolen refresh token was detected) the token is refused
immediately. The lookup is a single indexed query.

Organisation policy is enforced here too, for every API call:
  * a suspended organisation's members are refused;
  * if the organisation requires two-factor authentication, a member without it can only reach
    the endpoints needed to turn it on (and to sign out) until they do.
"""
from django.utils import timezone
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

from .tokens import SID_CLAIM

TOUCH_INTERVAL_SECONDS = 300  # update "last seen" at most every 5 minutes per session

# Reachable while the organisation's 2FA requirement is unmet.
MFA_SETUP_ALLOWED = (
    "/api/auth/me/", "/api/auth/mfa/", "/api/auth/logout/", "/api/auth/token/refresh/", "/api/auth/sessions/",
    "/api/organizations/current/", "/api/health/",
)


class SessionAwareJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        # Imported here, not at the top: DRF loads this class while rest_framework.views is still
        # initialising, and common.exceptions imports rest_framework.views (a circular import).
        from common.exceptions import MfaSetupRequired, OrganizationSuspended

        org = user.organization if user.organization_id else None
        if org is not None:
            if not org.is_active:
                raise OrganizationSuspended()
            if org.require_mfa and not user.mfa_enabled and not request.path.startswith(MFA_SETUP_ALLOWED):
                raise MfaSetupRequired()
        return user, token

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        sid = validated_token.get(SID_CLAIM)
        if sid:
            from .models import UserSession

            session = UserSession.objects.filter(sid=sid).only("id", "revoked_at", "last_seen_at", "user_id").first()
            if session is None or session.revoked_at is not None or session.user_id != user.pk:
                raise AuthenticationFailed("This session has been signed out.", code="token_not_valid")
            now = timezone.now()
            if (now - session.last_seen_at).total_seconds() > TOUCH_INTERVAL_SECONDS:
                UserSession.objects.filter(pk=session.pk).update(last_seen_at=now)
        if user.is_locked:
            raise AuthenticationFailed("This account is temporarily locked.", code="token_not_valid")
        return user
