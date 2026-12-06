"""
Social sign-in endpoints (Google, Facebook, GitHub). See accounts/oauth.py for the protocol code.

  GET /api/auth/social/providers/            -> which providers are configured (buttons to show)
  GET /api/auth/social/<provider>/start/      -> sets a short-lived signed cookie, redirects to the provider
  GET /api/auth/social/<provider>/callback/   -> provider redirects back here with ?code&state

On success the callback sets the normal HttpOnly refresh cookie and redirects the browser to
/auth/complete in the React app, which exchanges that cookie for an access token exactly like a
page reload does. Errors redirect to /login?social_error=<code>; nothing sensitive is put in a URL.

Account matching, in order:
  1. this provider identity was linked before -> that account;
  2. an account with the same email exists AND the provider says the email is verified -> link it;
  3. otherwise create a new account (email already verified by the provider, no local password).
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import IntegrityError, transaction
from django.http import HttpResponseRedirect
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from activity.services import record_activity
from common.choices import ActivityAction, ActivitySeverity
from common.exceptions import AccountDisabled, AccountLocked, EmailNotVerified, OrganizationSuspended
from common.responses import ok

from . import oauth
from .models import Role, SocialAccount
from .verification import make_mfa_ticket

logger = logging.getLogger("accounts.social")
User = get_user_model()
STATE_COOKIE = "spp_oauth"
STATE_SALT = "spp.accounts.oauth-state"
STATE_MAX_AGE = 600  # the user has 10 minutes to finish signing in at the provider


def configured_providers() -> dict[str, oauth.Provider]:
    providers = oauth.all_providers(settings.FACEBOOK_GRAPH_VERSION)
    return {pid: p for pid, p in providers.items()
            if settings.SOCIAL_AUTH.get(pid, {}).get("client_id") and settings.SOCIAL_AUTH.get(pid, {}).get("client_secret")}


def redirect_uri(provider_id: str) -> str:
    return f"{settings.SOCIAL_REDIRECT_BASE}/api/auth/social/{provider_id}/callback/"


def _frontend(path: str, **params) -> str:
    query = f"?{urlencode(params)}" if params else ""
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}{query}"


def _fail(code: str) -> HttpResponseRedirect:
    response = HttpResponseRedirect(_frontend("/login", social_error=code))
    response.delete_cookie(STATE_COOKIE, path="/api/auth/social/")
    return response


class SocialProvidersView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(tags=["auth"], summary="Configured social sign-in providers", responses={200: None})
    def get(self, request):
        return ok([{"id": p.id, "name": p.name} for p in configured_providers().values()])


class SocialStartView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "social"

    @extend_schema(tags=["auth"], summary="Start social sign-in (browser redirect)", responses={302: None})
    def get(self, request, provider: str):
        p = configured_providers().get(provider)
        if p is None:
            return _fail("provider_not_configured")
        state = oauth.new_state()
        verifier, challenge = oauth.pkce_pair() if p.pkce else (None, None)
        cookie = signing.dumps({"p": provider, "s": state, "v": verifier,
                                "n": oauth.safe_next(request.GET.get("next"))}, salt=STATE_SALT)
        url = oauth.authorize_url(p, client_id=settings.SOCIAL_AUTH[provider]["client_id"],
                                  redirect_uri=redirect_uri(provider), state=state, code_challenge=challenge)
        response = HttpResponseRedirect(url)
        # SameSite=Lax (not Strict): the provider sends the browser back with a top-level GET from its
        # own site, and a Strict cookie would not be included in that request.
        response.set_cookie(STATE_COOKIE, cookie, max_age=STATE_MAX_AGE, path="/api/auth/social/",
                            httponly=True, samesite="Lax", secure=settings.JWT_REFRESH_COOKIE["secure"])
        return response


class SocialCallbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "social"

    @extend_schema(tags=["auth"], summary="Social sign-in callback (browser redirect)", responses={302: None})
    def get(self, request, provider: str):
        p = configured_providers().get(provider)
        if p is None:
            return _fail("provider_not_configured")
        if request.GET.get("error"):
            return _fail("cancelled")  # the person declined at the provider

        try:
            saved = signing.loads(request.COOKIES.get(STATE_COOKIE, ""), salt=STATE_SALT, max_age=STATE_MAX_AGE)
        except signing.BadSignature:
            return _fail("expired")
        if saved.get("p") != provider or not request.GET.get("state") or request.GET.get("state") != saved.get("s"):
            record_activity(ActivityAction.LOGIN_FAILED, request=request, status_code=400, severity=ActivitySeverity.MEDIUM,
                            description=f"Social sign-in rejected: state mismatch ({provider})", metadata={"provider": provider})
            return _fail("state_mismatch")

        creds = settings.SOCIAL_AUTH[provider]
        try:
            token = oauth.exchange_code(p, code=request.GET.get("code", ""), client_id=creds["client_id"],
                                        client_secret=creds["client_secret"], redirect_uri=redirect_uri(provider),
                                        code_verifier=saved.get("v"))
            profile = oauth.fetch_profile(p, token, graph_version=settings.FACEBOOK_GRAPH_VERSION)
        except oauth.OAuthError as exc:
            logger.warning("Social sign-in with %s failed: %s", provider, exc)
            return _fail(exc.code)

        try:
            user, created = resolve_account(profile)
        except SocialAccountError as exc:
            return _fail(exc.code)

        from .views import complete_login, ensure_can_sign_in

        try:
            ensure_can_sign_in(request, user)
        except AccountLocked:
            return _fail("account_locked")
        except AccountDisabled:
            return _fail("account_disabled")
        except EmailNotVerified:
            return _fail("email_not_verified")
        except OrganizationSuspended:
            return _fail("organization_suspended")

        if created:
            record_activity(ActivityAction.REGISTER, request=request, user=user, status_code=201,
                            description=f"Account created via {p.name} for {user.username}", metadata={"provider": provider})
        if user.mfa_enabled:
            ticket = make_mfa_ticket(user, method=provider, next_path=saved.get("n", ""))
            response = HttpResponseRedirect(_frontend("/login/2fa", ticket=ticket, next=saved.get("n", "/dashboard")))
        else:
            api_response = complete_login(request, user, method=provider)
            response = HttpResponseRedirect(_frontend("/auth/complete", next=saved.get("n", "/dashboard")))
            for cookie in api_response.cookies.values():  # carry the refresh cookie over to the redirect
                response.cookies[cookie.key] = cookie
        response.delete_cookie(STATE_COOKIE, path="/api/auth/social/")
        return response


class SocialAccountError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _unique_username(hint: str) -> str:
    base = re.sub(r"[^\w.@+-]", "", hint or "")[:30] or "user"
    if len(base) < 3:
        base = f"{base}user"
    candidate, n = base, 1
    while User.objects.filter(username__iexact=candidate).exists():
        n += 1
        candidate = f"{base}{n}"
    return candidate


@transaction.atomic
def resolve_account(profile: oauth.SocialProfile) -> tuple[object, bool]:
    """Find or create the local account for a provider identity. Returns (user, created)."""
    link = SocialAccount.objects.select_related("user").filter(provider=profile.provider, provider_uid=profile.uid).first()
    if link is not None:
        link.last_login_at = timezone.now()
        link.save(update_fields=["last_login_at"])
        return link.user, False

    if not profile.email or not profile.email_verified:
        # Without a verified email we can't safely link or create an account (someone could claim
        # another person's address at the provider).
        raise SocialAccountError("email_unverified")

    user = User.objects.filter(email__iexact=profile.email).first()
    created = False
    if user is None:
        # A brand-new person joins the company whose email domain matches (company SSO-style sign-up).
        from rest_framework.exceptions import ValidationError

        from organizations.services import resolve_membership

        try:
            membership = resolve_membership(profile.email)
        except ValidationError:
            raise SocialAccountError("no_organization") from None
        org = membership.organization
        user = User(username=_unique_username(profile.username_hint), email=profile.email,
                    first_name=profile.first_name[:150], last_name=profile.last_name[:150],
                    role=Role.USER, organization=org, clearance=org.default_clearance if org else "INTERNAL",
                    email_verified=True, email_verified_at=timezone.now())
        user.set_unusable_password()  # signs in through the provider; can add a password via "Forgot password"
        user.save()
        created = True
    elif not user.email_verified:
        # The provider has verified this address, which proves ownership just like our own link would.
        # Nobody ever proved they owned it when this local account was registered, so its password,
        # 2FA and sessions may belong to someone else who signed up with this person's address first
        # ("pre-account takeover"). Remove them: the real owner signs in through the provider and can
        # set a password later with "Forgot password".
        from . import mfa
        from .tokens import revoke_all_refresh_tokens

        user.set_unusable_password()
        user.email_verified = True
        user.email_verified_at = timezone.now()
        user.save(update_fields=["password", "email_verified", "email_verified_at", "updated_at"])
        if user.mfa_enabled or user.mfa_secret or user.mfa_pending_secret:
            mfa.disable(user)
        revoke_all_refresh_tokens(user)
    try:
        SocialAccount.objects.create(user=user, provider=profile.provider, provider_uid=profile.uid,
                                     email=profile.email, last_login_at=timezone.now())
    except IntegrityError:
        raise SocialAccountError("already_linked") from None
    return user, created

