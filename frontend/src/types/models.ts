/** Domain types mirroring the API serializers. Keep in sync with backend serializers. */
export type Role = "ADMIN" | "USER";
export type Gender = "MALE" | "FEMALE" | "OTHER" | "PREFER_NOT_TO_SAY";
export type Severity = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type ActivitySeverity = "INFO" | Severity;
export type AlertStatus = "NEW" | "ACKNOWLEDGED" | "RESOLVED";
export type EventStatus = "OPEN" | "INVESTIGATING" | "CLOSED";
export type ActionTaken = "LOGGED" | "ALERTED" | "BLOCKED" | "ACCOUNT_LOCKED";
export type Sensitivity = "PUBLIC" | "INTERNAL" | "CONFIDENTIAL" | "HIGHLY_CONFIDENTIAL";
export type FileSecurityStatus = "CLEAN" | "FLAGGED" | "QUARANTINED";

export type ActivityAction =
  | "REGISTER" | "LOGIN" | "LOGOUT" | "LOGIN_FAILED" | "TOKEN_REFRESH"
  | "PROFILE_UPDATE" | "PASSWORD_CHANGE" | "PREDICTION"
  | "FILE_UPLOAD" | "FILE_ACCESS" | "FILE_DOWNLOAD" | "FILE_DELETE"
  | "DATA_EXPORT" | "UNAUTHORIZED_REQUEST" | "SECURITY_EVENT" | "USER_MANAGEMENT" | "MODEL_MANAGEMENT" | "ALERT_MANAGEMENT"
  | "EMAIL_VERIFIED" | "PASSWORD_RESET" | "MFA_CHANGE" | "SESSION_REVOKED" | "REPORT_EXPORT"
  | "PERSONA_VIEW" | "FILE_SHARE" | "FILE_SHARE_REVOKE" | "ORGANIZATION";

export type Clearance = "PUBLIC" | "INTERNAL" | "CONFIDENTIAL";
export type SocialProviderId = "google" | "facebook" | "github";

export type SecurityEventType =
  | "UNAUTHORIZED_ACCESS" | "SUSPICIOUS_DOWNLOAD" | "SUSPICIOUS_UPLOAD" | "MULTIPLE_FAILED_ATTEMPTS"
  | "SENSITIVE_FILE_ACCESS" | "ABNORMAL_ACTIVITY" | "DATA_EXPORT" | "TOKEN_ABUSE"
  | "DATA_LEAK_ATTEMPT" | "EXCESSIVE_SHARING";

export interface UserRef {
  id: number;
  username: string;
}

export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  age: number | null;
  gender: Gender | "";
  role: Role;
  is_active: boolean;
  is_locked: boolean;
  created_at: string;
  updated_at: string;
  last_login: string | null;
  email_verified: boolean;
  department: string;
  clearance: Clearance;
  mfa_enabled: boolean;
  email_alerts: boolean;
  /** False for accounts created through Google/Facebook/GitHub until they set a password. */
  has_password: boolean;
  social_providers: SocialProviderId[];
  /** The company this account belongs to (null: platform operator or single-company install). */
  organization: OrganizationRef | null;
  /** Runs the service: sees every company (superuser without a company). */
  is_platform_admin: boolean;
}

export interface OrganizationRef {
  id: number;
  name: string;
  slug: string;
  primary_color: string;
  require_mfa: boolean;
}

export interface PersonaLabel {
  id: number;
  cluster_id: number;
  key: string;
  label: string;
  description: string;
  color: string;
}

export interface PersonaRef {
  key: string;
  label: string;
  color: string;
}

export interface ModelVersion {
  id: number;
  version: string;
  algorithm: string;
  n_clusters: number;
  feature_names: string[];
  silhouette_score: number | null;
  davies_bouldin: number | null;
  inertia: number | null;
  trained_rows: number;
  is_active: boolean;
  created_at: string;
  labels: PersonaLabel[];
}

export interface ActiveModelInfo {
  model_version: string;
  feature_names: string[];
  labels: PersonaLabel[];
}

export interface PredictionInput {
  age: number;
  gender: Gender;
  income: number;
  spending_score: number;
  activity_frequency: number;
}

export interface Recommendation {
  id: number;
  persona_key: string;
  title: string;
  body: string;
  priority: number;
}

export interface Prediction {
  id: number;
  user: UserRef;
  input: PredictionInput;
  persona: PersonaRef;
  cluster_id: number;
  /** Assignment certainty 1 − d1/d2 in [0, 1]. Not a probability. */
  confidence: number;
  model_version: string;
  created_at: string;
  recommendations?: Recommendation[];
}

export interface ActivityLog {
  id: number;
  user: UserRef | null;
  action: ActivityAction;
  description: string;
  severity: ActivitySeverity;
  ip_address: string | null;
  user_agent: string;
  endpoint: string;
  http_method: string;
  status_code: number | null;
  timestamp: string;
}

export interface SecurityEvent {
  id: number;
  user: UserRef | null;
  event_type: SecurityEventType;
  resource: string;
  severity: Severity;
  description: string;
  source_ip: string | null;
  status: EventStatus;
  action_taken: ActionTaken;
  rule_code: string | null;
  /** Repeats folded into this event during the rule's cooldown. */
  hit_count: number;
  timestamp: string;
  last_seen_at: string;
}

export interface Alert {
  id: number;
  user: UserRef | null;
  alert_type: SecurityEventType;
  title: string;
  message: string;
  severity: Severity;
  status: AlertStatus;
  security_event: number | null;
  created_at: string;
  acknowledged_at: string | null;
  acknowledged_by: UserRef | null;
  resolved_at: string | null;
  resolved_by: UserRef | null;
  resolution_note: string;
}

export interface AlertStats {
  /** Unresolved (NEW + ACKNOWLEDGED) alerts per severity. */
  open_by_severity: Record<Severity, number>;
  by_status: Record<AlertStatus, number>;
}

export interface DetectionRule {
  id: number;
  code: string;
  name: string;
  description: string;
  threshold: number;
  window_minutes: number;
  cooldown_minutes: number;
  severity: Severity;
  is_enabled: boolean;
  updated_at: string;
  /** ORGANIZATION: this company's own tuned copy. DEFAULT: the platform default (copied on first change). */
  scope?: "ORGANIZATION" | "DEFAULT";
}

export interface ProtectedFile {
  id: number;
  original_filename: string;
  mime_type: string;
  extension: string;
  size_bytes: number;
  sha256: string;
  sensitivity: Sensitivity;
  security_status: FileSecurityStatus;
  owner: UserRef;
  description: string;
  /** Attribute-based access: "" = no department restriction. */
  department: string;
  /** Stored with AES-256-GCM encryption at rest. */
  encrypted: boolean;
  uploaded_at: string;
  can_download: boolean;
  can_delete: boolean;
  can_edit: boolean;
}

export interface BehaviorProfile {
  user: UserRef;
  window_hours: number;
  indicators: {
    logins: number;
    failed_logins: number;
    downloads: number;
    uploads: number;
    file_accesses: number;
    predictions: number;
    total_requests: number;
    distinct_ips: number;
    exports: number;
    rejected_requests: number;
  };
  /** z-score of the latest hour vs the user's own 14-day baseline; null until enough history exists. */
  anomaly_score: number | null;
  baseline: { mean_hourly: number; std_hourly: number; hours: number } | null;
  flags: string[];
}

export interface DashboardSummary {
  scope: "system" | "personal";
  total_users: number | null;
  active_users: number | null;
  total_predictions: number;
  open_alerts: number;
  suspicious_activities: number;
  protected_files: number;
}

export interface CountByDate { date: string; count: number }

export interface DashboardCharts {
  persona_distribution: { key: string; label: string; color: string; count: number }[];
  activity_trend: CountByDate[];
  prediction_trend: CountByDate[];
  security_events_by_type: { event_type: SecurityEventType; count: number }[];
  alerts_by_severity: { severity: Severity; count: number }[];
  activity_by_action: { action: ActivityAction; count: number }[];
}

// ---------------------------------------------------------------- account security
export interface SocialProvider { id: SocialProviderId; name: string }

export interface UserSession {
  id: number;
  method: string;
  ip_address: string | null;
  user_agent: string;
  created_at: string;
  last_seen_at: string;
  is_current: boolean;
}

export interface MfaSetup { secret: string; otpauth_uri: string; qr_svg: string | null }

export type RiskBand = "LOW" | "GUARDED" | "ELEVATED" | "HIGH";
export interface RiskFactor { factor: string; points: number; detail: string }
export interface RiskResult { score: number; band: RiskBand; factors: RiskFactor[] }
export interface RankedRisk extends RiskResult {
  user: { id: number; username: string; email: string; role: Role; department: string };
}

export type EmailKind = "VERIFY_EMAIL" | "PASSWORD_RESET" | "SECURITY_ALERT" | "SECURITY_NOTICE" | "NEW_LOGIN"
  | "INVITATION" | "FILE_SHARED";
export interface EmailLogEntry {
  id: number;
  kind: EmailKind;
  to_email: string;
  subject: string;
  status: "QUEUED" | "SENT" | "FAILED";
  error: string;
  related_alert_id: number | null;
  created_at: string;
  sent_at: string | null;
}

// ---------------------------------------------------------------- supervised comparison
export interface ComparisonModelResult {
  name: string;
  accuracy: number;
  precision_macro: number;
  recall_macro: number;
  f1_macro: number;
  cv_accuracy_mean: number;
  cv_accuracy_std: number;
  train_ms: number;
  predict_us_per_row: number;
  per_class: { cluster_id: number; precision: number; recall: number; f1: number; support: number }[];
  confusion_matrix: number[][];
}

export interface ComparisonReport {
  model_version: string;
  created_at: string;
  rows: number;
  train_rows: number;
  test_rows: number;
  split: string;
  label_source: string;
  classes: { cluster_id: number; label: string; count: number }[];
  feature_names: string[];
  models: ComparisonModelResult[];
  best_model: string;
  feature_importance_random_forest: { feature: string; importance: number }[];
  decision_tree_depth: number;
  decision_tree_leaves: number;
  explainable_rules: string;
  interpretation: string;
}

// ---------------------------------------------------------------- assistant
export interface ChatLink { label: string; to: string }
export interface ChatReply {
  reply: string;
  intent: string;
  confidence: number;
  links: ChatLink[];
  suggestions: string[];
}

// ---------------------------------------------------------------- organisations (multi-company)
export type OrgStatus = "ACTIVE" | "SUSPENDED";
export type OrgPlan = "FREE" | "BUSINESS" | "ENTERPRISE";

export interface OrganizationBrand {
  id: number;
  name: string;
  slug: string;
  primary_color: string;
  logo: string;
  require_mfa: boolean;
}

export interface Organization extends OrganizationBrand {
  status: OrgStatus;
  plan: OrgPlan;
  max_users: number;
  member_count: number;
  seats_left: number | null;
  invite_code: string;
  invite_link: string;
  allowed_email_domains: string[];
  allow_domain_signup: boolean;
  default_clearance: Clearance;
  log_retention_days: number;
  created_at: string;
}

export interface OrganizationUpdate {
  name?: string;
  primary_color?: string;
  logo?: string;
  allowed_email_domains?: string[];
  allow_domain_signup?: boolean;
  require_mfa?: boolean;
  default_clearance?: Clearance;
  log_retention_days?: number;
}

export interface Invitation {
  id: number;
  email: string;
  role: Role;
  invited_by: string | null;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
  status: "PENDING" | "ACCEPTED" | "REVOKED" | "EXPIRED";
}

export interface InviteLookup {
  organization: OrganizationBrand;
  email: string;
  role: Role;
  personal: boolean;
}

export interface PlatformSummary {
  organizations: number;
  active_organizations: number;
  users: number;
  users_without_organization: number;
}

// ---------------------------------------------------------------- file sharing
export interface Person { id: number; username: string; name: string; department: string }
export interface Colleague extends Person { clearance: Clearance; role: Role }
export type ShareStatus = "ACTIVE" | "REVOKED" | "EXPIRED" | "USED_UP" | "FILE_DELETED";

export interface FileShare {
  id: number;
  file: { id: number; original_filename: string; sensitivity: Sensitivity; size_bytes: number; extension: string;
          encrypted: boolean; department: string };
  sender: Person;
  recipient: Person;
  message: string;
  status: ShareStatus;
  expires_at: string | null;
  max_downloads: number | null;
  download_count: number;
  created_at: string;
  first_opened_at: string | null;
  last_downloaded_at: string | null;
  revoked_at: string | null;
}

export interface ShareRequest {
  recipients: number[];
  message?: string;
  expires_in_days?: number | null;
  max_downloads?: number | null;
}

// ---------------------------------------------------------------- protected persona view
export interface PersonaReveal {
  model_version: string;
  persona: PersonaLabel;
  recommendations: Recommendation[];
  your_predictions_in_cluster: number;
  latest_prediction: Prediction | null;
}
