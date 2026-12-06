import { useState } from "react";
import { Download, FileText, MailCheck } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { Badge } from "../../components/ui/Badge";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { Pagination } from "../../components/ui/Pagination";
import { FilterBar } from "../../components/ui/FilterBar";
import { FilterSelect } from "../../components/ui/Field";
import { EmptyState, ErrorState, LoadingState } from "../../components/ui/StateViews";
import { RiskSummary, BAND_TONE } from "../../components/security/RiskCard";
import { securityApi } from "../../api/securityApi";
import { notificationApi } from "../../api/notificationApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { usePaginatedList } from "../../hooks/usePaginatedList";
import { useToast } from "../../context/ToastContext";
import { PAGE_SIZE } from "../../utils/constants";
import { formatDateTime, humanize } from "../../utils/format";
import type { EmailLogEntry, RankedRisk } from "../../types/models";

function RiskTable() {
  const risk = useAsync(() => securityApi.riskRanking(25), []);
  const [open, setOpen] = useState<number | null>(null);
  if (risk.error) return <ErrorState error={risk.error} onRetry={risk.reload} />;
  if (!risk.data) return <LoadingState />;
  const rows = risk.data;
  if (!rows.length) return <EmptyState title="No users with risk signals" hint="Scores appear when security events, lockouts or unprotected admin accounts exist." />;
  return (
    <ul className="divide-y divide-line">
      {rows.map((r: RankedRisk) => (
        <li key={r.user.id} className="py-3">
          <button type="button" onClick={() => setOpen(open === r.user.id ? null : r.user.id)}
                  className="flex w-full items-center justify-between gap-3 text-left" aria-expanded={open === r.user.id}>
            <div className="min-w-0">
              <p className="font-semibold">{r.user.username} <span className="text-xs font-normal text-ink-muted">{r.user.role === "ADMIN" ? "admin" : "user"}{r.user.department ? ` · ${r.user.department}` : ""}</span></p>
              <p className="truncate text-xs text-ink-muted">{r.factors.filter((f) => f.points > 0).map((f) => f.factor).join(" · ") || "No risk factors"}</p>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xl font-bold tabular-nums">{r.score}</span>
              <Badge tone={BAND_TONE[r.band]}>{humanize(r.band)}</Badge>
            </div>
          </button>
          {open === r.user.id && <div className="mt-3 rounded-xl bg-canvas p-3"><RiskSummary risk={r} /></div>}
        </li>
      ))}
    </ul>
  );
}

function ReportPanel() {
  const toast = useToast();
  const [days, setDays] = useState(30);
  const [busy, setBusy] = useState<"pdf" | "csv" | null>(null);
  const download = async (format: "pdf" | "csv") => {
    setBusy(format);
    try {
      await securityApi.downloadReport(days, format);
      toast.success("Report downloaded.");
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };
  return (
    <Panel title="Security report" description="Alerts, rules that fired, highest-risk users and two-factor coverage. Downloads are audited.">
      <div className="flex flex-wrap items-end gap-3">
        <FilterSelect label="Period" value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
          <option value="7">Last 7 days</option>
          <option value="30">Last 30 days</option>
          <option value="90">Last 90 days</option>
        </FilterSelect>
        <Button icon={<FileText className="h-4 w-4" aria-hidden />} loading={busy === "pdf"} onClick={() => download("pdf")}>Download PDF</Button>
        <Button variant="secondary" icon={<Download className="h-4 w-4" aria-hidden />} loading={busy === "csv"} onClick={() => download("csv")}>CSV</Button>
      </div>
    </Panel>
  );
}

const EMAIL_TONE = { SENT: "positive", FAILED: "high", QUEUED: "neutral" } as const;

function EmailLogPanel() {
  const list = usePaginatedList(notificationApi.emails, { kind: "", status: "", ordering: "-created_at" });
  const columns: Column<EmailLogEntry>[] = [
    { key: "time", header: "Time", render: (e) => <span className="whitespace-nowrap">{formatDateTime(e.created_at)}</span> },
    { key: "kind", header: "Type", render: (e) => humanize(e.kind) },
    { key: "to", header: "To", render: (e) => <span className="break-all">{e.to_email}</span> },
    { key: "subject", header: "Subject", hideBelow: "lg", render: (e) => e.subject },
    { key: "status", header: "Status", render: (e) => <span title={e.error || undefined}><Badge tone={EMAIL_TONE[e.status]}>{humanize(e.status)}</Badge></span> },
  ];
  return (
    <Panel title="Email log" description="Every email the system sent: verification, password reset, alerts to admins, security notices.">
      <FilterBar onReset={list.resetFilters}>
        <FilterSelect label="Type" value={String(list.filters.kind)} onChange={(e) => list.setFilter("kind", e.target.value)}>
          <option value="">All types</option>
          {["VERIFY_EMAIL", "PASSWORD_RESET", "SECURITY_ALERT", "SECURITY_NOTICE", "NEW_LOGIN"].map((k) => <option key={k} value={k}>{humanize(k)}</option>)}
        </FilterSelect>
        <FilterSelect label="Status" value={String(list.filters.status)} onChange={(e) => list.setFilter("status", e.target.value)}>
          <option value="">Any status</option>
          <option value="SENT">Sent</option>
          <option value="FAILED">Failed</option>
          <option value="QUEUED">Queued</option>
        </FilterSelect>
      </FilterBar>
      <DataTable caption="Emails" columns={columns} rows={list.items} rowKey={(e) => e.id} loading={list.loading}
        error={list.error} onRetry={list.reload} emptyTitle="No emails sent yet" />
      <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
    </Panel>
  );
}

export default function RiskReportsPage() {
  return (
    <>
      <PageHeader title="Risk & Reports"
        description="Explainable risk scores for every user, downloadable security reports, and a log of the emails the system sent." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title="Highest-risk users" description="Recent security events (recent ones weigh more), open alerts, lockouts, failed sign-ins and 2FA status. Click a user for the breakdown.">
          <RiskTable />
        </Panel>
        <div className="space-y-6">
          <ReportPanel />
          <Panel title="How emails are sent" description="Configured on the server in .env.">
            <p className="flex items-start gap-2 text-sm text-ink-soft"><MailCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand" aria-hidden />
              Administrators get an email for every new high or critical alert (at most 30 per hour). Users get notices
              when their account is locked, their password changes or they sign in from a new location.</p>
          </Panel>
        </div>
      </div>
      <div className="mt-6"><EmailLogPanel /></div>
    </>
  );
}
