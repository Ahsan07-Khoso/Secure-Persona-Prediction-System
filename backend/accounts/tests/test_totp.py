"""TOTP (RFC 6238) and recovery codes. No database needed."""
import base64
import hashlib

import pytest

from accounts import totp

# RFC 6238 Appendix B test vectors (SHA-1, 8 digits), secret "12345678901234567890".
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()
RFC_VECTORS = [
    (59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
    (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130"),
]


@pytest.mark.parametrize("at,expected", RFC_VECTORS)
def test_rfc6238_vectors(at, expected):
    assert totp.hotp(totp._key(RFC_SECRET), totp.time_step(at), digits=8, digest=hashlib.sha1) == expected


def test_rfc4226_hotp_vectors():
    key = b"12345678901234567890"
    expected = ["755224", "287082", "359152", "969429", "338314", "254676", "287922", "162583", "399871", "520489"]
    assert [totp.hotp(key, i) for i in range(10)] == expected


def test_verify_accepts_current_and_adjacent_steps_only():
    secret = totp.generate_secret()
    now = 1_700_000_000
    assert totp.verify(secret, totp.code_at(secret, now), at=now) == totp.time_step(now)
    assert totp.verify(secret, totp.code_at(secret, now - 30), at=now) is not None
    assert totp.verify(secret, totp.code_at(secret, now + 30), at=now) is not None
    assert totp.verify(secret, totp.code_at(secret, now - 90), at=now) is None


def test_verify_refuses_replay_of_a_used_code():
    secret = totp.generate_secret()
    now = 1_700_000_000
    code = totp.code_at(secret, now)
    step = totp.verify(secret, code, at=now)
    assert step is not None
    assert totp.verify(secret, code, at=now, last_used_step=step) is None


@pytest.mark.parametrize("bad", ["", "12345", "1234567", "abcdef", None])
def test_verify_rejects_malformed_codes(bad):
    assert totp.verify(totp.generate_secret(), bad) is None


def test_code_with_spaces_is_accepted():
    secret = totp.generate_secret()
    code = totp.code_at(secret, 1_700_000_000)
    assert totp.verify(secret, f"{code[:3]} {code[3:]}", at=1_700_000_000) is not None


def test_secret_format_and_uri():
    secret = totp.generate_secret()
    assert len(secret) == 32 and secret.isalnum()
    uri = totp.provisioning_uri(secret, "ali@example.com", "Secure Persona")
    assert uri.startswith("otpauth://totp/Secure%20Persona%3Aali%40example.com?")
    assert f"secret={secret}" in uri and "issuer=Secure+Persona" in uri


def test_recovery_codes_are_single_use():
    codes = totp.generate_recovery_codes()
    assert len(codes) == 8 and len(set(codes)) == 8
    hashes = [totp.hash_recovery_code(c) for c in codes]
    remaining = totp.use_recovery_code(codes[3].upper(), hashes)
    assert remaining is not None and len(remaining) == 7
    assert totp.use_recovery_code(codes[3], remaining) is None
    assert totp.use_recovery_code("nope-nope", hashes) is None
