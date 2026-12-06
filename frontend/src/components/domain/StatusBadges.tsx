import { Badge, type BadgeTone } from "../ui/Badge";
import { humanize } from "../../utils/format";
import type {
  ActivitySeverity, AlertStatus, EventStatus, FileSecurityStatus, PersonaRef, Role, Sensitivity,
} from "../../types/models";

const SEVERITY_TONE: Record<ActivitySeverity, BadgeTone> = {
  INFO: "neutral", LOW: "low", MEDIUM: "medium", HIGH: "high", CRITICAL: "critical",
};
export const severityTone = (s: ActivitySeverity) => SEVERITY_TONE[s];

export function SeverityBadge({ severity }: { severity: ActivitySeverity }) {
  return <Badge tone={SEVERITY_TONE[severity]}>{humanize(severity)}</Badge>;
}

const ALERT_TONE: Record<AlertStatus, BadgeTone> = { NEW: "critical", ACKNOWLEDGED: "medium", RESOLVED: "positive" };
export function AlertStatusBadge({ status }: { status: AlertStatus }) {
  return <Badge tone={ALERT_TONE[status]}>{humanize(status)}</Badge>;
}

const EVENT_TONE: Record<EventStatus, BadgeTone> = { OPEN: "critical", INVESTIGATING: "medium", CLOSED: "neutral" };
export function EventStatusBadge({ status }: { status: EventStatus }) {
  return <Badge tone={EVENT_TONE[status]}>{humanize(status)}</Badge>;
}

const SENSITIVITY_TONE: Record<Sensitivity, BadgeTone> = {
  PUBLIC: "neutral", INTERNAL: "brand", CONFIDENTIAL: "high", HIGHLY_CONFIDENTIAL: "critical",
};
export function SensitivityBadge({ level }: { level: Sensitivity }) {
  return <Badge tone={SENSITIVITY_TONE[level]}>{humanize(level)}</Badge>;
}

const FILE_TONE: Record<FileSecurityStatus, BadgeTone> = { CLEAN: "positive", FLAGGED: "medium", QUARANTINED: "critical" };
export function FileStatusBadge({ status }: { status: FileSecurityStatus }) {
  return <Badge tone={FILE_TONE[status]}>{humanize(status)}</Badge>;
}

export function RoleBadge({ role }: { role: Role }) {
  return <Badge tone={role === "ADMIN" ? "brand" : "neutral"}>{role === "ADMIN" ? "Admin" : "User"}</Badge>;
}

export function ActiveBadge({ active, locked }: { active: boolean; locked?: boolean }) {
  if (locked) return <Badge tone="high">Locked</Badge>;
  return <Badge tone={active ? "positive" : "neutral"}>{active ? "Active" : "Deactivated"}</Badge>;
}

/** Persona colours come from the database (admin-editable), so they are applied inline. */
export function PersonaBadge({ persona }: { persona: PersonaRef }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-sm font-medium text-ink">
      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: persona.color }} aria-hidden />
      {persona.label}
    </span>
  );
}
