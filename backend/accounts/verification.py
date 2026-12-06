"""
Tokens for email verification, password reset and the two-step (2FA) sign-in.

* Email verification: a signed, timestamped value containing the user id AND the email address,
  so a link stops working if the address changes. Nothing is stored in the database.
* Password reset: Django's PasswordResetTokenGenerator. The token is derived from the password
  hash and last-login time, so it becomes invalid as soon as it is used (single use) or the
  password changes, and it expires after PASSWORD_RESET_TIMEOUT.
* MFA ticket: after a correct password for an account with 2FA, the client gets a short-lived
  signed ticket (5 minutes) instead of tokens; the code must be presented with that ticket.
"""
from __future__ import annotations

import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

EMAIL_SALT = "spp.accounts.verify-email"
MFA_SALT = "spp.accounts.mfa-ticket"
MFA_TICKET_SECONDS = 300


class TokenInvalid(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason  # "expired" or "invalid"


# ----------------------------------------------------------------------------- email verification
def make_email_token(user) -> str:
    return signing.dumps({"u": user.pk, "e": user.email.lower()}, salt=EMAIL_SALT, compress=True)


def read_email_token(token: str):
    """Return the user the token was issued for, or raise TokenInvalid."""
    try:
        data = signing.loads(token or "", salt=EMAIL_SALT, max_age=settings.EMAIL_VERIFICATION_HOURS * 3600)
    except signing.SignatureExpired as exc:
        raise TokenInvalid("expired") from exc
    except signing.BadSignature as exc:
        raise TokenInvalid("invalid") from exc
    user = get_user_model().objects.filter(pk=data.get("u")).first()
    if user is None or user.email.lower() != data.get("e"):
        raise TokenInvalid("invalid")
    return user


# ----------------------------------------------------------------------------- password reset
def make_password_reset_params(user) -> tuple[str, str]:
    return urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)


def read_password_reset_params(uid: str, token: str):
    try:
        pk = force_str(urlsafe_base64_decode(uid or ""))
        user = get_user_model().objects.filter(pk=pk).first()
    except (ValueError, TypeError, OverflowError):
        user = None
    if user is None or not default_token_generator.check_token(user, token or ""):
        raise TokenInvalid("invalid")
    return user


# ----------------------------------------------------------------------------- 2FA ticket
def make_mfa_ticket(user, *, method: str = "password", next_path: str = "") -> str:
    return signing.dumps({"u": user.pk, "m": method, "n": next_path, "r": secrets.token_hex(8)}, salt=MFA_SALT)


def read_mfa_ticket(ticket: str) -> tuple[object, str, str]:
    try:
        data = signing.loads(ticket or "", salt=MFA_SALT, max_age=MFA_TICKET_SECONDS)
    except signing.SignatureExpired as exc:
        raise TokenInvalid("expired") from exc
    except signing.BadSignature as exc:
        raise TokenInvalid("invalid") from exc
    user = get_user_model().objects.filter(pk=data.get("u")).first()
    if user is None or not user.mfa_enabled:
        raise TokenInvalid("invalid")
    return user, data.get("m", "password"), data.get("n", "")
