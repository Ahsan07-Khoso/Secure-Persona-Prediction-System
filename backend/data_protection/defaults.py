"""
Default detection rules (docs/ARCHITECTURE.md §8.2). They are inserted once after migrations
if missing; administrators then tune them in the UI. Existing rows are never overwritten.
"""
from common.choices import Severity

DEFAULT_RULES = [
    {
        "code": "FAILED_LOGIN_BURST", "name": "Repeated failed sign-ins",
        "description": "Failed sign-ins for one account or from one IP address within the window. Locks the account temporarily.",
        "threshold": 5, "window_minutes": 15, "cooldown_minutes": 15, "severity": Severity.HIGH,
        "parameters": {"lock_minutes": 15},
    },
    {
        "code": "UNAUTHORIZED_BURST", "name": "Repeated unauthorised requests",
        "description": "Requests rejected with 401/403 for one user or IP address within the window.",
        "threshold": 5, "window_minutes": 10, "cooldown_minutes": 30, "severity": Severity.MEDIUM, "parameters": {},
    },
    {
        "code": "CONFIDENTIAL_DENIED", "name": "Confidential file access denied",
        "description": "Someone who is not the owner or an administrator tried to open a confidential file. The request is blocked.",
        "threshold": 1, "window_minutes": 1, "cooldown_minutes": 5, "severity": Severity.HIGH, "parameters": {},
    },
    {
        "code": "HIGHLY_CONFIDENTIAL_DENIED", "name": "Highly confidential file access denied",
        "description": "Someone who is not the owner or an administrator tried to open a highly confidential file. The request is blocked.",
        "threshold": 1, "window_minutes": 1, "cooldown_minutes": 5, "severity": Severity.CRITICAL, "parameters": {},
    },
    {
        "code": "SENSITIVE_ACCESS_AUDIT", "name": "Highly confidential file accessed",
        "description": "Records every authorised download of a highly confidential file. Logged only; no alert.",
        "threshold": 1, "window_minutes": 1, "cooldown_minutes": 0, "severity": Severity.LOW,
        "parameters": {"alert": False},
    },
    {
        "code": "EXCESSIVE_DOWNLOADS", "name": "Excessive downloads",
        "description": "File downloads by one user within the window.",
        "threshold": 10, "window_minutes": 5, "cooldown_minutes": 30, "severity": Severity.HIGH,
        "parameters": {"block_during_window": False},
    },
    {
        "code": "SUSPICIOUS_UPLOAD", "name": "Suspicious uploads",
        "description": "A rejected file (disguised or blocked type), or too many uploads by one user within the window.",
        "threshold": 20, "window_minutes": 10, "cooldown_minutes": 30, "severity": Severity.MEDIUM, "parameters": {},
    },
    {
        "code": "BULK_EXPORT", "name": "Bulk data export",
        "description": "Data exports by one user within the window, or a single export larger than the row limit.",
        "threshold": 3, "window_minutes": 60, "cooldown_minutes": 60, "severity": Severity.MEDIUM,
        "parameters": {"max_rows": 5000},
    },
    {
        "code": "ABNORMAL_ACTIVITY", "name": "Abnormal activity volume",
        "description": "A user's hourly request count is far above their own baseline. The threshold is a z-score.",
        "threshold": 3, "window_minutes": 60, "cooldown_minutes": 120, "severity": Severity.MEDIUM,
        "parameters": {"baseline_days": 14, "min_history_days": 7},
    },
    {
        "code": "TOKEN_REUSE", "name": "Refresh token reuse",
        "description": "A refresh token that was already rotated or revoked was presented again. All of the user's sessions are revoked.",
        "threshold": 1, "window_minutes": 1, "cooldown_minutes": 10, "severity": Severity.HIGH, "parameters": {},
    },
    {
        "code": "SHARE_POLICY_VIOLATION", "name": "File share blocked by policy",
        "description": "Someone tried to send a file to a person who isn't allowed to read it (clearance, department, "
                       "or a highly confidential file shared by a non-administrator). The share is blocked.",
        "threshold": 1, "window_minutes": 1, "cooldown_minutes": 10, "severity": Severity.HIGH, "parameters": {},
    },
    {
        "code": "EXCESSIVE_SHARING", "name": "Excessive file sharing",
        "description": "Files shared by one user within the window - a typical sign of data being moved out before leaving.",
        "threshold": 15, "window_minutes": 60, "cooldown_minutes": 60, "severity": Severity.MEDIUM, "parameters": {},
    },
]
