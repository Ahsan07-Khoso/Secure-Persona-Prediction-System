"""Access to the master encryption key configured in settings (see common/crypto.py)."""
from functools import lru_cache

from django.conf import settings

from .crypto import parse_master_key


@lru_cache(maxsize=4)
def _parse(value: str, secret: str) -> bytes:
    return parse_master_key(value, fallback_secret=secret)


def master_key() -> bytes:
    return _parse(getattr(settings, "FILE_ENCRYPTION_KEY", "") or "", settings.SECRET_KEY)
