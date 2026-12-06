"""
Enumerations shared across apps. Kept in `common` so apps can import them without importing
each other's models (avoids circular imports). Values match frontend/src/types/models.ts.
"""
from django.db import models


class Gender(models.TextChoices):
    MALE = "MALE", "Male"
    FEMALE = "FEMALE", "Female"
    OTHER = "OTHER", "Other"
    PREFER_NOT_TO_SAY = "PREFER_NOT_TO_SAY", "Prefer not to say"


class Severity(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    CRITICAL = "CRITICAL", "Critical"


SEVERITY_RANK = {Severity.LOW: 1, Severity.MEDIUM: 2, Severity.HIGH: 3, Severity.CRITICAL: 4}


class ActivitySeverity(models.TextChoices):
    INFO = "INFO", "Info"
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    CRITICAL = "CRITICAL", "Critical"


class ActivityAction(models.TextChoices):
    REGISTER = "REGISTER", "Register"
    LOGIN = "LOGIN", "Login"
    LOGOUT = "LOGOUT", "Logout"
    LOGIN_FAILED = "LOGIN_FAILED", "Failed login"
    TOKEN_REFRESH = "TOKEN_REFRESH", "Token refresh"
    PROFILE_UPDATE = "PROFILE_UPDATE", "Profile update"
    PASSWORD_CHANGE = "PASSWORD_CHANGE", "Password change"
    PREDICTION = "PREDICTION", "Prediction"
    FILE_UPLOAD = "FILE_UPLOAD", "File upload"
    FILE_ACCESS = "FILE_ACCESS", "File access"
    FILE_DOWNLOAD = "FILE_DOWNLOAD", "File download"
    FILE_DELETE = "FILE_DELETE", "File delete"
    DATA_EXPORT = "DATA_EXPORT", "Data export"
    UNAUTHORIZED_REQUEST = "UNAUTHORIZED_REQUEST", "Unauthorized request"
    SECURITY_EVENT = "SECURITY_EVENT", "Security event"
    USER_MANAGEMENT = "USER_MANAGEMENT", "User management"
    MODEL_MANAGEMENT = "MODEL_MANAGEMENT", "Model management"
    ALERT_MANAGEMENT = "ALERT_MANAGEMENT", "Alert management"
    EMAIL_VERIFIED = "EMAIL_VERIFIED", "Email verified"
    PASSWORD_RESET = "PASSWORD_RESET", "Password reset"
    MFA_CHANGE = "MFA_CHANGE", "Two-factor change"
    SESSION_REVOKED = "SESSION_REVOKED", "Session revoked"
    REPORT_EXPORT = "REPORT_EXPORT", "Security report export"
    PERSONA_VIEW = "PERSONA_VIEW", "Protected persona view"
    FILE_SHARE = "FILE_SHARE", "File shared"
    FILE_SHARE_REVOKE = "FILE_SHARE_REVOKE", "File share revoked"
    ORGANIZATION = "ORGANIZATION", "Organisation management"


class SecurityEventType(models.TextChoices):
    UNAUTHORIZED_ACCESS = "UNAUTHORIZED_ACCESS", "Unauthorized access"
    SUSPICIOUS_DOWNLOAD = "SUSPICIOUS_DOWNLOAD", "Suspicious download"
    SUSPICIOUS_UPLOAD = "SUSPICIOUS_UPLOAD", "Suspicious upload"
    MULTIPLE_FAILED_ATTEMPTS = "MULTIPLE_FAILED_ATTEMPTS", "Multiple failed attempts"
    SENSITIVE_FILE_ACCESS = "SENSITIVE_FILE_ACCESS", "Sensitive file access"
    ABNORMAL_ACTIVITY = "ABNORMAL_ACTIVITY", "Abnormal activity"
    DATA_EXPORT = "DATA_EXPORT", "Data export"
    TOKEN_ABUSE = "TOKEN_ABUSE", "Token abuse"
    DATA_LEAK_ATTEMPT = "DATA_LEAK_ATTEMPT", "Data leak attempt"
    EXCESSIVE_SHARING = "EXCESSIVE_SHARING", "Excessive sharing"


class EventStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    INVESTIGATING = "INVESTIGATING", "Investigating"
    CLOSED = "CLOSED", "Closed"


class ActionTaken(models.TextChoices):
    LOGGED = "LOGGED", "Logged"
    ALERTED = "ALERTED", "Alerted"
    BLOCKED = "BLOCKED", "Blocked"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED", "Account locked"


class AlertStatus(models.TextChoices):
    NEW = "NEW", "New"
    ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
    RESOLVED = "RESOLVED", "Resolved"


class Sensitivity(models.TextChoices):
    PUBLIC = "PUBLIC", "Public"
    INTERNAL = "INTERNAL", "Internal"
    CONFIDENTIAL = "CONFIDENTIAL", "Confidential"
    HIGHLY_CONFIDENTIAL = "HIGHLY_CONFIDENTIAL", "Highly confidential"


class FileSecurityStatus(models.TextChoices):
    CLEAN = "CLEAN", "Clean"
    FLAGGED = "FLAGGED", "Flagged"
    QUARANTINED = "QUARANTINED", "Quarantined"
