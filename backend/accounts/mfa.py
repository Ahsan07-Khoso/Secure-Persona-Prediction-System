"""
Two-factor authentication (TOTP) for accounts. The secret is generated on the server, stored
AES-256-GCM encrypted (bound to the user id), and only becomes active after the user proves
their authenticator app works by entering a valid code.
"""
from __future__ import annotations

from django.conf import settings

from common.crypto import CryptoError, decrypt_text, encrypt_text
from common.keys import master_key

from . import totp


def _context(user) -> str:
    return f"mfa:{user.pk}"


def _seal(user, secret: str) -> str:
    return encrypt_text(master_key(), secret, context=_context(user))


def _open(user, sealed: str) -> str | None:
    if not sealed:
        return None
    try:
        return decrypt_text(master_key(), sealed, context=_context(user))
    except CryptoError:
        return None


def qr_svg(uri: str) -> str | None:
    """An inline SVG QR code for the otpauth:// link, if the optional `qrcode` package is installed."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return None
    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    data = image.to_string()
    return data.decode() if isinstance(data, bytes) else data


def start_setup(user) -> dict:
    secret = totp.generate_secret()
    user.mfa_pending_secret = _seal(user, secret)
    user.save(update_fields=["mfa_pending_secret", "updated_at"])
    uri = totp.provisioning_uri(secret, user.email or user.username, settings.MFA_ISSUER)
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": qr_svg(uri)}


def confirm_setup(user, code: str) -> list[str] | None:
    """Activate 2FA if `code` matches the pending secret. Returns the one-time recovery codes."""
    secret = _open(user, user.mfa_pending_secret)
    step = totp.verify(secret, code) if secret else None
    if step is None:
        return None
    codes = totp.generate_recovery_codes()
    user.mfa_secret = user.mfa_pending_secret
    user.mfa_pending_secret = ""
    user.mfa_enabled = True
    user.mfa_last_step = step
    user.mfa_recovery_codes = [totp.hash_recovery_code(c) for c in codes]
    user.save(update_fields=["mfa_secret", "mfa_pending_secret", "mfa_enabled", "mfa_last_step", "mfa_recovery_codes", "updated_at"])
    return codes


def verify_code(user, code: str) -> str | None:
    """
    Check a sign-in code: a 6-digit authenticator code (not reusable) or a recovery code
    (consumed on use). Returns "totp" or "recovery" on success, else None.
    """
    code = (code or "").strip()
    secret = _open(user, user.mfa_secret)
    if secret and code.replace(" ", "").isdigit():
        step = totp.verify(secret, code, last_used_step=user.mfa_last_step)
        if step is not None:
            user.mfa_last_step = step
            user.save(update_fields=["mfa_last_step"])
            return "totp"
        return None
    remaining = totp.use_recovery_code(code, list(user.mfa_recovery_codes or []))
    if remaining is not None:
        user.mfa_recovery_codes = remaining
        user.save(update_fields=["mfa_recovery_codes"])
        return "recovery"
    return None


def disable(user) -> None:
    user.mfa_enabled = False
    user.mfa_secret = ""
    user.mfa_pending_secret = ""
    user.mfa_last_step = None
    user.mfa_recovery_codes = []
    user.save(update_fields=["mfa_enabled", "mfa_secret", "mfa_pending_secret", "mfa_last_step", "mfa_recovery_codes", "updated_at"])
