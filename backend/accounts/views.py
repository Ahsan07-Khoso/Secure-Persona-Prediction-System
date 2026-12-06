"""
Authentication endpoints (/api/auth/). See accounts/tokens.py for how tokens and sessions are stored.
Every outcome that matters for security is written to the activity log.

Sign-in is a small pipeline shared by password, two-factor and social sign-in (complete_login):
  credentials ok -> account usable (active, not locked, email verified) -> 2FA if enabled
  -> new session + tokens -> audit log -> "new sign-in" email for an unfamiliar location.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import RefreshToken, UntypedToken

from activity.services import record_activity
from common.choices import ActivityAction, ActivitySeverity
from common.exceptions import (
    AccountDisabled, AccountLocked, EmailNotVerified, InvalidCredentials, LinkInvalid, MfaInvalid,
    OrganizationSuspended, SessionInvalid,
)
from common.request import get_client_ip, get_user_agent
from common.responses import created, ok
from data_protection import engine
from notifications import services as mail
from notifications.models import EmailKind

from . import mfa
from .models import UserSession
from .serializers import (
    ChangePasswordSerializer, EmailOnlySerializer, LoginSerializer, MfaCodeSerializer, MfaDisableSerializer,
    MfaVerifySerializer, PasswordResetConfirmSerializer, PreferencesSerializer, ProfileSerializer, RegisterSerializer,
    SessionSerializer, TokenSerializer, UserSerializer,
)
from .tokens import (
    SID_CLAIM, clear_refresh_cookie, issue_tokens, read_refresh_cookie, revoke_all_refresh_tokens, revoke_session,
    set_refresh_cookie,
)
from .verification import (
    TokenInvalid, make_mfa_ticket, read_email_token, read_mfa_ticket, read_password_reset_params,
)

User = get_user_model()
TAG = ["auth"]
AccessOnly = inline_serializer("AccessToken", {"access": serializers.CharField()})
LoginResult = inline_serializer("LoginResult", {
    "access": serializers.CharField(required=False), "user": UserSerializer(required=False),
    "mfa_required": serializers.BooleanField(required=False), "mfa_ticket": serializers.CharField(required=False),
})
GENERIC_EMAIL_REPLY = "If an account exists for that address, we've sent an email with the next step."
NEW_LOCATION_DAYS = 30
RESEND_COOLDOWN_SECONDS = 60  # one verification / reset email per address per minute


# ----------------------------------------------------------------------------- shared sign-in steps
def ensure_can_sign_in(request, user, *, identifier: str = "") -> None:
    """Checks every sign-in method must pass after the credentials are proven."""
    if not user.is_active:
        _record_failed(request, user, identifier or user.username, "account deactivated")
        raise AccountDisabled()
    if user.is_locked:
        _record_failed(request, user, identifier or user.username, "account locked")
        raise AccountLocked()
    if settings.REQUIRE_EMAIL_VERIFICATION and not user.email_verified and not user.is_superuser:
        raise EmailNotVerified()
    org = user.organization if user.organization_id else None
    if org is not None and not org.is_active:
        _record_failed(request, user, identifier or user.username, "organisation suspended")
        raise OrganizationSuspended()


def _record_failed(request, user, identifier: str, reason: str) -> None:
    # The attempted identifier is recorded (it is a username/email, not a secret); the password never is.
    log = record_activity(ActivityAction.LOGIN_FAILED, request=request, user=user, status_code=401,
                          severity=ActivitySeverity.LOW, description=f"Failed sign-in: {reason}",
                          metadata={"identifier": identifier[:254], "reason": reason})
    engine.on_failed_login(request, user=user, activity=log)  # may lock the account


def _is_new_location(user, ip: str | None) -> bool:
    since = timezone.now() - timedelta(days=NEW_LOCATION_DAYS)
    history = UserSession.objects.filter(user=user, created_at__gte=since)
    return history.exists() and not history.filter(ip_address=ip).exists()


def complete_login(request, user, *, method: str = "password", message: str = "Signed in."):
    """Create the session, issue tokens, audit, and notify about unfamiliar sign-ins."""
    ip = get_client_ip(request)
    new_location = _is_new_location(user, ip)
    access, refresh = issue_tokens(user, request=request, method=method)
    update_last_login(None, user)
    record_activity(ActivityAction.LOGIN, request=request, user=user, status_code=200,
                    description=f"{user.username} signed in ({method})", metadata={"method": method})
    if new_location:
        mail.send_new_login_notice(user, ip=ip, user_agent=get_user_agent(request), method=method)
    response = ok({"access": access, "user": UserSerializer(user).data}, message)
    set_refresh_cookie(response, refresh)
    return response


def _current_sid(request) -> str | None:
    token = getattr(request, "auth", None)
    try:
        return token.get(SID_CLAIM) if token is not None else None
    except AttributeError:
        return None


# ----------------------------------------------------------------------------- registration & email
class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

    @extend_schema(tags=TAG, summary="Create an account (sends a verification email)", request=RegisterSerializer,
                   responses={201: UserSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        record_activity(ActivityAction.REGISTER, request=request, user=user, status_code=201,
                        description=f"Account created for {user.username}")
        if not user.email_verified:
            mail.send_verification_email(user)
            return created(UserSerializer(user).data, "Account created. Check your inbox to verify your email address.")
        return created(UserSerializer(user).data, "Account created.")


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email"

    @extend_schema(tags=TAG, summary="Confirm an email address from the link in the email", request=TokenSerializer,
                   responses={200: UserSerializer, 400: OpenApiResponse(description="LINK_INVALID")})
    def post(self, request):
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = read_email_token(serializer.validated_data["token"])
        except TokenInvalid as exc:
            raise LinkInvalid("This verification link has expired. Request a new one." if exc.reason == "expired"
                              else "This verification link is invalid.") from None
        if user.email_verified:
            return ok(UserSerializer(user).data, "Your email address is already verified. You can sign in.")
        user.email_verified = True
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified", "email_verified_at", "updated_at"])
        record_activity(ActivityAction.EMAIL_VERIFIED, request=request, user=user, status_code=200,
                        description=f"{user.username} verified {user.email}")
        return ok(UserSerializer(user).data, "Email verified. You can sign in now.")


class ResendVerificationView(APIView):
    """Always answers the same way, so it can't be used to discover which emails are registered."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email"

    @extend_schema(tags=TAG, summary="Send the verification email again", request=EmailOnlySerializer, responses={200: None})
    def post(self, request):
        serializer = EmailOnlySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=serializer.validated_data["email"].strip()).first()
        # Per-address cooldown on top of the per-IP throttle, so one inbox can't be flooded. The reply
        # is identical either way, so the cooldown reveals nothing about which addresses exist.
        if (user is not None and user.is_active and not user.email_verified
                and not mail.recently_sent(EmailKind.VERIFY_EMAIL, user.email, RESEND_COOLDOWN_SECONDS)):
            mail.send_verification_email(user)
        return ok(None, GENERIC_EMAIL_REPLY)


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email"

    @extend_schema(
        tags=TAG,
        summary="Email a password reset link",
        request=EmailOnlySerializer,
        responses={200: None}
    )
    def post(self, request):
        import logging

        logger = logging.getLogger(__name__)
        logger.info("Password reset API called")

        serializer = EmailOnlySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].strip()

        user = User.objects.filter(
            email__iexact=email,
            is_active=True
        ).first()

        if user is None:
            logger.info("Reset skipped: no active account")

        elif mail.recently_sent(
            EmailKind.PASSWORD_RESET,
            user.email,
            RESEND_COOLDOWN_SECONDS
        ):
            logger.info("Reset skipped: resend cooldown active")

        else:
            logger.info(
                "Sending password reset email; provider=%s",
                settings.EMAIL_PROVIDER
            )

            log = mail.send_password_reset_email(user)
            log.refresh_from_db()

            logger.info(
                "Password reset email status: %s",
                log.status
            )

            if log.error:
                logger.warning(
                    "Password reset email failed; log_id=%s",
                    log.pk
                )

            record_activity(
                ActivityAction.PASSWORD_RESET,
                request=request,
                user=user,
                status_code=200,
                description="Password reset link requested"
            )

        return ok(None, GENERIC_EMAIL_REPLY)



class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email"

    @extend_schema(tags=TAG, summary="Set a new password from a reset link", request=PasswordResetConfirmSerializer,
                   responses={200: None, 400: OpenApiResponse(description="LINK_INVALID")})
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            user = read_password_reset_params(data["uid"], data["token"])
        except TokenInvalid:
            raise LinkInvalid("This reset link is invalid, already used or expired. Request a new one.") from None
        try:
            validate_password(data["new_password"], user=user)
        except Exception as exc:  # django.core.exceptions.ValidationError
            raise ValidationError({"new_password": list(getattr(exc, "messages", [str(exc)]))}) from None
        user.set_password(data["new_password"])
        # Proving control of the inbox also confirms the address and lifts a lockout.
        user.email_verified = True
        user.locked_until = None
        user.save(update_fields=["password", "email_verified", "locked_until", "updated_at"])
        revoked = revoke_all_refresh_tokens(user)
        record_activity(ActivityAction.PASSWORD_RESET, request=request, user=user, status_code=200,
                        description="Password reset by email link; all sessions signed out",
                        metadata={"sessions_revoked": revoked})
        mail.send_security_notice(user, "Your password was changed",
                                  ["Your password was reset using the link sent to this address.",
                                   "For your security, every device was signed out."])
        return ok(None, "Password updated. Sign in with your new password.")



# ----------------------------------------------------------------------------- sign in / out
class LoginView(APIView):
    """
    Accepts a username or an email. The same error is returned for an unknown account and for a
    wrong password, and an unknown account still costs one password hash, so response time
    doesn't reveal which accounts exist. Accounts with 2FA get a short-lived ticket instead of tokens.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(tags=TAG, summary="Sign in", request=LoginSerializer, responses={200: LoginResult,
                   401: OpenApiResponse(description="AUTHENTICATION_FAILED"),
                   403: OpenApiResponse(description="ACCOUNT_LOCKED, ACCOUNT_DISABLED or EMAIL_NOT_VERIFIED")})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = serializer.validated_data["identifier"].strip()
        password = serializer.validated_data["password"]

        user = User.objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier)).first()

        if user is not None and user.is_locked:
            _record_failed(request, user, identifier, "account locked")
            raise AccountLocked()

        if user is None or not user.check_password(password):
            if user is None:
                make_password(password)  # equalise timing with the "wrong password" path
            _record_failed(request, user, identifier, "invalid credentials")
            raise InvalidCredentials()

        ensure_can_sign_in(request, user, identifier=identifier)
        if user.mfa_enabled:
            return ok({"mfa_required": True, "mfa_ticket": make_mfa_ticket(user)},
                      "Enter the code from your authenticator app.")
        return complete_login(request, user)

    # Kept for callers and tests that used the old private helper.
    _failed = staticmethod(_record_failed)


class MfaVerifyView(APIView):
    """Second sign-in step for accounts with two-factor authentication."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    @extend_schema(tags=TAG, summary="Complete sign-in with a 2FA or recovery code", request=MfaVerifySerializer,
                   responses={200: LoginResult, 401: OpenApiResponse(description="MFA_INVALID or TOKEN_INVALID")})
    def post(self, request):
        serializer = MfaVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user, method, _next = read_mfa_ticket(serializer.validated_data["ticket"])
        except TokenInvalid:
            raise SessionInvalid("Your sign-in attempt expired. Start again.") from None
        ensure_can_sign_in(request, user)
        used = mfa.verify_code(user, serializer.validated_data["code"])
        if used is None:
            _record_failed(request, user, user.username, "invalid 2FA code")  # counts towards lockout
            raise MfaInvalid()
        if used == "recovery":
            remaining = len(user.mfa_recovery_codes)
            record_activity(ActivityAction.MFA_CHANGE, request=request, user=user, status_code=200,
                            severity=ActivitySeverity.MEDIUM, description=f"Signed in with a recovery code ({remaining} left)")
        return complete_login(request, user, method=method)


class TokenRefreshView(APIView):
    """
    Exchange the refresh cookie for a new access token. The refresh token is rotated: the old one
    is blacklisted and a new cookie is set. Requests from other origins are refused.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []  # an expired access token in the header must not block refreshing

    @extend_schema(tags=TAG, summary="Refresh the access token (uses the HttpOnly cookie)", request=None,
                   responses={200: AccessOnly, 401: OpenApiResponse(description="TOKEN_INVALID")})
    def post(self, request):
        origin = request.META.get("HTTP_ORIGIN")
        allowed = {settings.FRONTEND_URL, *getattr(settings, "CSRF_TRUSTED_ORIGINS", []), request.build_absolute_uri("/").rstrip("/")}
        if origin and origin not in allowed:
            raise SessionInvalid("This request came from an untrusted origin.")

        raw = read_refresh_cookie(request)
        if not raw:
            raise SessionInvalid()
        try:
            old = RefreshToken(raw)  # verifies signature, expiry and blacklist
        except TokenError:
            self._check_reuse(request, raw)
            raise SessionInvalid()

        user = User.objects.filter(pk=old.get(jwt_settings.USER_ID_CLAIM)).first()
        sid = old.get(SID_CLAIM)
        try:
            old.blacklist()
        except AttributeError:  # blacklist app not installed; rotation still issues a new token
            pass
        if user is None or not user.is_active or user.is_locked:
            raise SessionInvalid()
        if sid and not UserSession.objects.filter(sid=sid, user=user, revoked_at__isnull=True).exists():
            raise SessionInvalid()

        access, refresh = issue_tokens(user, request=request, sid=sid)
        response = ok({"access": access}, "Session refreshed.")
        set_refresh_cookie(response, refresh)
        return response

    REUSE_GRACE_SECONDS = 10  # two tabs refreshing at the same moment is not an attack

    @staticmethod
    def _check_reuse(request, raw: str) -> None:
        """
        A token with a valid signature that is already blacklisted means someone replayed an old
        refresh token (typical of token theft). Outside the short grace period, revoke every session.
        """
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

        try:
            payload = UntypedToken(raw).payload  # verifies signature + expiry, but not the blacklist
        except Exception:  # noqa: BLE001 - forged or expired: nothing to investigate
            return
        entry = BlacklistedToken.objects.select_related("token").filter(token__jti=payload.get("jti")).first()
        if entry is None:
            return
        # A session the user signed out on purpose is not theft: its old token is simply dead.
        sid = payload.get(SID_CLAIM)
        if sid and UserSession.objects.filter(sid=sid, revoked_at__isnull=False).exists():
            return
        if (timezone.now() - entry.blacklisted_at).total_seconds() < TokenRefreshView.REUSE_GRACE_SECONDS:
            return
        user = User.objects.filter(pk=payload.get(jwt_settings.USER_ID_CLAIM)).first()
        engine.on_token_reuse(request, user=user, jti=str(payload.get("jti", "")))


class LogoutView(APIView):
    """Revoke the current session and clear the cookie. Works even if the access token expired."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(tags=TAG, summary="Sign out", request=None, responses={200: None})
    def post(self, request):
        raw = read_refresh_cookie(request)
        user = None
        if raw:
            try:
                token = RefreshToken(raw)
                user = User.objects.filter(pk=token.get(jwt_settings.USER_ID_CLAIM)).first()
                token.blacklist()
                sid = token.get(SID_CLAIM)
                if sid:
                    UserSession.objects.filter(sid=sid, revoked_at__isnull=True).update(revoked_at=timezone.now())
            except TokenError:
                pass  # already expired or revoked: nothing left to revoke
        if user is not None:
            record_activity(ActivityAction.LOGOUT, request=request, user=user, status_code=200,
                            description=f"{user.username} signed out")
        response = ok(None, "Signed out.")
        clear_refresh_cookie(response)
        return response


# ----------------------------------------------------------------------------- own account
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Current user", responses={200: UserSerializer})
    def get(self, request):
        return ok(UserSerializer(request.user).data)


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Update own profile", request=ProfileSerializer, responses={200: UserSerializer})
    def patch(self, request):
        return self._update(request, partial=True)

    @extend_schema(tags=TAG, summary="Replace own profile", request=ProfileSerializer, responses={200: UserSerializer})
    def put(self, request):
        return self._update(request, partial=False)

    def _update(self, request, partial: bool):
        serializer = ProfileSerializer(request.user, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        changed = sorted(k for k, v in serializer.validated_data.items() if getattr(request.user, k) != v)
        user = serializer.save()
        message = "Profile saved."
        if "email" in changed:
            # A new address must be confirmed before it can be used to sign in or receive resets.
            user.email_verified = False
            user.email_verified_at = None
            user.save(update_fields=["email_verified", "email_verified_at"])
            mail.send_verification_email(user)
            message = "Profile saved. We sent a verification link to your new email address."
        if changed:
            record_activity(ActivityAction.PROFILE_UPDATE, request=request, status_code=200,
                            description=f"Updated {', '.join(changed)}", metadata={"fields": changed})
        return ok(UserSerializer(user).data, message)


class ChangePasswordView(APIView):
    """Change password, sign out every other session, and keep this one signed in."""

    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Change own password", request=ChangePasswordSerializer, responses={200: AccessOnly})
    def put(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        sid = _current_sid(request)
        revoked = revoke_all_refresh_tokens(user, except_sid=sid)
        record_activity(ActivityAction.PASSWORD_CHANGE, request=request, status_code=200,
                        description="Password changed; other sessions signed out", metadata={"sessions_revoked": revoked})
        mail.send_security_notice(user, "Your password was changed",
                                  ["Your account password was just changed.", "Every other device was signed out."])
        access, refresh = issue_tokens(user, request=request, sid=sid)
        response = ok({"access": access}, "Password changed.")
        set_refresh_cookie(response, refresh)
        return response


class PreferencesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Update notification preferences", request=PreferencesSerializer,
                   responses={200: UserSerializer})
    def patch(self, request):
        serializer = PreferencesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request.user.email_alerts = serializer.validated_data["email_alerts"]
        request.user.save(update_fields=["email_alerts", "updated_at"])
        return ok(UserSerializer(request.user).data, "Preferences saved.")


# ----------------------------------------------------------------------------- two-factor setup
SetupResult = inline_serializer("MfaSetup", {"secret": serializers.CharField(), "otpauth_uri": serializers.CharField(),
                                             "qr_svg": serializers.CharField(allow_null=True)})
CodesResult = inline_serializer("MfaRecoveryCodes", {"recovery_codes": serializers.ListField(child=serializers.CharField())})


class MfaSetupView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Start 2FA setup (returns a secret and QR code)", request=None, responses={200: SetupResult})
    def post(self, request):
        if request.user.mfa_enabled:
            raise ValidationError({"code": ["Two-factor authentication is already on."]})
        return ok(mfa.start_setup(request.user), "Scan the QR code with your authenticator app, then enter a code.")


class MfaEnableView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    @extend_schema(tags=TAG, summary="Turn on 2FA by confirming a code", request=MfaCodeSerializer, responses={200: CodesResult})
    def post(self, request):
        serializer = MfaCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        codes = mfa.confirm_setup(request.user, serializer.validated_data["code"])
        if codes is None:
            raise MfaInvalid()
        record_activity(ActivityAction.MFA_CHANGE, request=request, status_code=200, severity=ActivitySeverity.MEDIUM,
                        description="Two-factor authentication turned on")
        mail.send_security_notice(request.user, "Two-factor authentication is on",
                                  ["Two-factor authentication was turned on for your account.",
                                   "Keep your recovery codes somewhere safe."])
        return ok({"recovery_codes": codes}, "Two-factor authentication is on. Save your recovery codes now.")


class MfaDisableView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    @extend_schema(tags=TAG, summary="Turn off 2FA (needs password and a code)", request=MfaDisableSerializer,
                   responses={200: UserSerializer})
    def post(self, request):
        serializer = MfaDisableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.mfa_enabled:
            return ok(UserSerializer(user).data, "Two-factor authentication is already off.")
        if user.has_usable_password() and not user.check_password(serializer.validated_data.get("password") or ""):
            raise ValidationError({"password": ["Your password is incorrect."]})
        if mfa.verify_code(user, serializer.validated_data["code"]) is None:
            raise MfaInvalid()
        mfa.disable(user)
        record_activity(ActivityAction.MFA_CHANGE, request=request, status_code=200, severity=ActivitySeverity.MEDIUM,
                        description="Two-factor authentication turned off")
        mail.send_security_notice(user, "Two-factor authentication was turned off",
                                  ["Two-factor authentication was turned off for your account."])
        return ok(UserSerializer(user).data, "Two-factor authentication is off.")


# ----------------------------------------------------------------------------- sessions
class SessionListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="My signed-in devices", responses={200: SessionSerializer(many=True)})
    def get(self, request):
        sid = _current_sid(request)
        rows = UserSession.objects.filter(user=request.user, revoked_at__isnull=True,
                                          last_seen_at__gte=timezone.now() - settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"])
        data = [{"id": s.pk, "method": s.method, "ip_address": s.ip_address, "user_agent": s.user_agent,
                 "created_at": s.created_at, "last_seen_at": s.last_seen_at, "is_current": s.sid == sid} for s in rows[:50]]
        return ok(SessionSerializer(data, many=True).data)

    @extend_schema(tags=TAG, summary="Sign out every other device", request=None, responses={200: None})
    def post(self, request):
        revoked = revoke_all_refresh_tokens(request.user, except_sid=_current_sid(request))
        record_activity(ActivityAction.SESSION_REVOKED, request=request, status_code=200,
                        description="Signed out all other devices", metadata={"tokens_revoked": revoked})
        return ok(None, "Signed out of every other device.")


class SessionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Sign out one device", request=None, responses={200: None})
    def delete(self, request, pk: int):
        session = UserSession.objects.filter(pk=pk, user=request.user, revoked_at__isnull=True).first()
        if session is None:
            raise NotFound()
        revoke_session(session)
        record_activity(ActivityAction.SESSION_REVOKED, request=request, status_code=200,
                        description=f"Signed out a {session.method} session from {session.ip_address or 'unknown IP'}",
                        metadata={"session_id": session.pk})
        return ok(None, "That device has been signed out.")
