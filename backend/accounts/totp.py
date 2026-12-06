"""
Time-based one-time passwords (RFC 6238), as used by Google Authenticator, Microsoft
Authenticator, Authy, etc. Implemented with the standard library so it can be audited and tested
on its own (no Django imports).

* Secret: 160 random bits, base32-encoded (the format authenticator apps expect).
* Code: HMAC-SHA1 over the 30-second time step, dynamically truncated to 6 digits (RFC 4226).
* Verification accepts the previous and next step (±30 s) for clock drift, compares in constant
  time, and returns the matched step so the caller can refuse to accept the same code twice.
* Recovery codes are single-use; only their SHA-256 hashes are stored.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

DIGITS = 6
PERIOD = 30
DRIFT_STEPS = 1


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    cleaned = secret.replace(" ", "").upper()
    return base64.b32decode(cleaned + "=" * (-len(cleaned) % 8))


def hotp(key: bytes, counter: int, digits: int = DIGITS, digest=hashlib.sha1) -> str:
    mac = hmac.new(key, struct.pack(">Q", counter), digest).digest()
    offset = mac[-1] & 0x0F
    code = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(code % 10**digits).zfill(digits)


def time_step(at: float | None = None) -> int:
    return int((time.time() if at is None else at) // PERIOD)


def code_at(secret: str, at: float | None = None) -> str:
    return hotp(_key(secret), time_step(at))


def verify(secret: str, code: str, *, at: float | None = None, last_used_step: int | None = None) -> int | None:
    """Return the matched time step if `code` is valid and not a replay, otherwise None."""
    code = (code or "").replace(" ", "").replace("-", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    try:
        key = _key(secret)
    except Exception:  # noqa: BLE001 - corrupt secret: treat as invalid code
        return None
    now = time_step(at)
    for step in range(now - DRIFT_STEPS, now + DRIFT_STEPS + 1):
        if hmac.compare_digest(hotp(key, step), code):
            if last_used_step is not None and step <= last_used_step:
                return None  # this code (or an older one) was already used
            return step
    return None


def provisioning_uri(secret: str, account: str, issuer: str) -> str:
    """otpauth:// link encoded in the QR code that authenticator apps scan."""
    label = quote(f"{issuer}:{account}")
    query = urlencode({"secret": secret, "issuer": issuer, "algorithm": "SHA1", "digits": DIGITS, "period": PERIOD})
    return f"otpauth://totp/{label}?{query}"


# ----------------------------------------------------------------------------- recovery codes
def generate_recovery_codes(count: int = 8) -> list[str]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alike characters
    return ["-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(2)) for _ in range(count)]


def hash_recovery_code(code: str) -> str:
    return hashlib.sha256(code.strip().lower().replace(" ", "").encode()).hexdigest()


def use_recovery_code(code: str, hashes: list[str]) -> list[str] | None:
    """Return the remaining hashes if `code` matched one (which is consumed), else None."""
    candidate = hash_recovery_code(code)
    for stored in hashes:
        if hmac.compare_digest(stored, candidate):
            return [h for h in hashes if h != stored]
    return None
