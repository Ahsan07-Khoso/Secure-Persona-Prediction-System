"""Logging filter that masks secrets so passwords/tokens never reach log output."""
import logging
import re

SENSITIVE_KEYS = ("password", "token", "refresh", "access", "authorization", "secret")
_PATTERN = re.compile(
    r"(?i)(['\"]?(?:%s)[\w-]*['\"]?\s*[:=]\s*)(['\"]?)[^'\",\s}]+" % "|".join(SENSITIVE_KEYS)
)


def redact(text: str) -> str:
    """Replace the value part of key=value / "key": "value" pairs whose key looks sensitive."""
    return _PATTERN.sub(r"\1\2***", text)


def redact_mapping(data):
    """Recursively redact a dict/list before it is stored as activity metadata."""
    if isinstance(data, dict):
        return {
            k: "***" if any(s in str(k).lower() for s in SENSITIVE_KEYS) else redact_mapping(v)
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_mapping(v) for v in data]
    return data


class RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.getMessage()))
        record.args = ()
        return True
