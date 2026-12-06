import type {
  ActivityAction, ActivitySeverity, AlertStatus, EventStatus, Gender, Role,
  SecurityEventType, Sensitivity, Severity,
} from "../types/models";

export const SEVERITIES: Severity[] = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];
export const ACTIVITY_SEVERITIES: ActivitySeverity[] = ["INFO", ...SEVERITIES];
export const ALERT_STATUSES: AlertStatus[] = ["NEW", "ACKNOWLEDGED", "RESOLVED"];
export const EVENT_STATUSES: EventStatus[] = ["OPEN", "INVESTIGATING", "CLOSED"];
export const SENSITIVITIES: Sensitivity[] = ["PUBLIC", "INTERNAL", "CONFIDENTIAL", "HIGHLY_CONFIDENTIAL"];
export const ROLES: Role[] = ["USER", "ADMIN"];
export const GENDERS: { value: Gender; label: string }[] = [
  { value: "FEMALE", label: "Female" },
  { value: "MALE", label: "Male" },
  { value: "OTHER", label: "Other" },
  { value: "PREFER_NOT_TO_SAY", label: "Prefer not to say" },
];
export const ACTIVITY_ACTIONS: ActivityAction[] = [
  "LOGIN", "LOGOUT", "LOGIN_FAILED", "REGISTER", "TOKEN_REFRESH", "PROFILE_UPDATE", "PASSWORD_CHANGE",
  "PREDICTION", "FILE_UPLOAD", "FILE_ACCESS", "FILE_DOWNLOAD", "FILE_DELETE", "DATA_EXPORT",
  "UNAUTHORIZED_REQUEST", "SECURITY_EVENT", "USER_MANAGEMENT", "MODEL_MANAGEMENT", "ALERT_MANAGEMENT",
  "EMAIL_VERIFIED", "PASSWORD_RESET", "MFA_CHANGE", "SESSION_REVOKED", "REPORT_EXPORT",
  "PERSONA_VIEW", "FILE_SHARE", "FILE_SHARE_REVOKE",
];
export const EVENT_TYPES: SecurityEventType[] = [
  "UNAUTHORIZED_ACCESS", "SUSPICIOUS_DOWNLOAD", "SUSPICIOUS_UPLOAD", "MULTIPLE_FAILED_ATTEMPTS",
  "SENSITIVE_FILE_ACCESS", "ABNORMAL_ACTIVITY", "DATA_EXPORT", "TOKEN_ABUSE", "DATA_LEAK_ATTEMPT", "EXCESSIVE_SHARING",
];

/** What each sensitivity level means for access. Mirrors the backend policy (ARCHITECTURE.md §7). */
export const SENSITIVITY_HELP: Record<Sensitivity, string> = {
  PUBLIC: "Any signed-in user can view and download.",
  INTERNAL: "Any signed-in user can view and download.",
  CONFIDENTIAL: "Only you and administrators can open it. Denied attempts raise an alert.",
  HIGHLY_CONFIDENTIAL: "Only you and administrators can open it. Every access is audited and only admins can delete it.",
};

/** Client-side pre-check only. The server re-validates type, content and size. */
export const UPLOAD_ALLOWED_EXTENSIONS = [".pdf", ".docx", ".xlsx", ".csv", ".txt", ".png", ".jpg", ".jpeg"];
export const UPLOAD_MAX_BYTES = 10 * 1024 * 1024;

export const PAGE_SIZE = 20;
