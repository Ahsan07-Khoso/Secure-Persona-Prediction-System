import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { Button } from "../components/ui/Button";
import { Modal } from "../components/ui/Modal";
import { DataTable, type Column } from "../components/ui/DataTable";
import { Pagination } from "../components/ui/Pagination";
import { FilterBar, SearchInput } from "../components/ui/FilterBar";
import { FilterSelect, TextAreaField } from "../components/ui/Field";
import { AlertStatusBadge, SeverityBadge } from "../components/domain/StatusBadges";
import { UserCell } from "../components/domain/UserCell";
import { alertApi } from "../api/alertApi";
import { toApiError } from "../api/errors";
import { usePaginatedList } from "../hooks/usePaginatedList";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { ALERT_STATUSES, PAGE_SIZE, SEVERITIES } from "../utils/constants";
import { cn } from "../utils/cn";
import { formatDateTime, humanize } from "../utils/format";
import type { Alert } from "../types/models";

const EDGE: Record<Alert["severity"], string> = {
  LOW: "border-l-severity-low", MEDIUM: "border-l-severity-medium", HIGH: "border-l-severity-high", CRITICAL: "border-l-severity-critical",
};

function AlertDetail({ alert, isAdmin, onClose, onChanged }: {
  alert: Alert; isAdmin: boolean; onClose: () => void; onChanged: (a: Alert) => void;
}) {
  const toast = useToast();
  const [note, setNote] = useState("");
  const [noteError, setNoteError] = useState<string>();
  const [busy, setBusy] = useState<"ack" | "resolve" | null>(null);

  const acknowledge = async () => {
    setBusy("ack");
    try {
      onChanged(await alertApi.acknowledge(alert.id));
      toast.success("Alert acknowledged.");
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };

  const resolve = async () => {
    if (!note.trim()) {
      setNoteError("Describe what was done, so the resolution is auditable.");
      return;
    }
    setBusy("resolve");
    try {
      onChanged(await alertApi.resolve(alert.id, note.trim()));
      toast.success("Alert resolved.");
      onClose();
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };

  const canAct = isAdmin && alert.status !== "RESOLVED";
  return (
    <Modal
      open
      size="lg"
      title={alert.title}
      onClose={onClose}
      footer={canAct ? (
        <>
          {alert.status === "NEW" && <Button variant="secondary" loading={busy === "ack"} disabled={busy !== null} onClick={acknowledge}>Acknowledge</Button>}
          <Button loading={busy === "resolve"} disabled={busy !== null} onClick={resolve}>Resolve alert</Button>
        </>
      ) : undefined}
    >
      <div className="space-y-4 text-sm">
        <div className="flex flex-wrap gap-2">
          <SeverityBadge severity={alert.severity} />
          <AlertStatusBadge status={alert.status} />
          <span className="text-ink-muted">{humanize(alert.alert_type)}</span>
        </div>
        <p className="text-ink-soft">{alert.message}</p>
        <dl className="grid grid-cols-1 gap-x-6 gap-y-2 rounded-md bg-canvas p-4 sm:grid-cols-2">
          <div><dt className="text-ink-muted">User</dt><dd><UserCell user={alert.user} /></dd></div>
          <div><dt className="text-ink-muted">Created</dt><dd>{formatDateTime(alert.created_at)}</dd></div>
          <div><dt className="text-ink-muted">Acknowledged</dt><dd>{alert.acknowledged_at ? `${formatDateTime(alert.acknowledged_at)} by ${alert.acknowledged_by?.username ?? "—"}` : "—"}</dd></div>
          <div><dt className="text-ink-muted">Resolved</dt><dd>{alert.resolved_at ? `${formatDateTime(alert.resolved_at)} by ${alert.resolved_by?.username ?? "—"}` : "—"}</dd></div>
          {alert.security_event && <div><dt className="text-ink-muted">Security event</dt><dd>#{alert.security_event}</dd></div>}
        </dl>
        {alert.resolution_note && (
          <div><p className="font-medium">Resolution note</p><p className="mt-1 text-ink-soft">{alert.resolution_note}</p></div>
        )}
        {canAct && (
          <TextAreaField
            label="Resolution note"
            hint="Required to resolve. Recorded with your name."
            value={note}
            error={noteError}
            onChange={(e) => { setNote(e.target.value); setNoteError(undefined); }}
          />
        )}
        {!isAdmin && <p className="text-xs text-ink-muted">Administrators review and resolve alerts.</p>}
      </div>
    </Modal>
  );
}

export default function AlertsPage() {
  const { isAdmin } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const list = usePaginatedList(alertApi.list, {
    search: "",
    severity: searchParams.get("severity") ?? "",
    status: searchParams.get("status") ?? "",
    ordering: "-created_at",
  });
  const [selected, setSelected] = useState<Alert | null>(null);

  // Deep link from the dashboard: /alerts?open=<id>
  const openId = searchParams.get("open");
  useEffect(() => {
    if (!openId) return;
    alertApi.get(Number(openId)).then(setSelected).catch(() => undefined);
  }, [openId]);

  const close = () => {
    setSelected(null);
    if (openId) {
      searchParams.delete("open");
      setSearchParams(searchParams, { replace: true });
    }
  };

  const columns: Column<Alert>[] = [
    { key: "severity", header: "Severity", render: (a) => <SeverityBadge severity={a.severity} /> },
    {
      key: "title", header: "Alert",
      render: (a) => (
        <div className="min-w-[12rem]">
          <p className="font-medium">{a.title}</p>
          <p className="text-xs text-ink-muted">{humanize(a.alert_type)}</p>
        </div>
      ),
    },
    { key: "description", header: "Description", hideBelow: "xl", className: "max-w-sm", render: (a) => <span className="line-clamp-2 text-ink-soft">{a.message}</span> },
    { key: "user", header: "User", hideBelow: "md", render: (a) => <UserCell user={a.user} /> },
    { key: "status", header: "Status", render: (a) => <AlertStatusBadge status={a.status} /> },
    { key: "created", header: "Created", render: (a) => <span className="whitespace-nowrap">{formatDateTime(a.created_at)}</span> },
    { key: "resolved", header: "Resolved", hideBelow: "lg", render: (a) => <span className="whitespace-nowrap text-ink-muted">{formatDateTime(a.resolved_at)}</span> },
  ];

  return (
    <>
      <PageHeader
        title="Security alerts"
        description={isAdmin ? "Alerts raised by the leakage-prevention rules. Open one to acknowledge or resolve it." : "Alerts raised about activity on your account."}
      />
      <Panel>
        <FilterBar onReset={list.resetFilters}>
          <SearchInput value={String(list.filters.search)} onChange={(v) => list.setFilter("search", v)} placeholder="Title, description or user" />
          <FilterSelect label="Severity" value={String(list.filters.severity)} onChange={(e) => list.setFilter("severity", e.target.value)}>
            <option value="">Any severity</option>
            {SEVERITIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </FilterSelect>
          <FilterSelect label="Status" value={String(list.filters.status)} onChange={(e) => list.setFilter("status", e.target.value)}>
            <option value="">Any status</option>
            {ALERT_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </FilterSelect>
        </FilterBar>
        <DataTable
          caption="Security alerts"
          columns={columns}
          rows={list.items}
          rowKey={(a) => a.id}
          loading={list.loading}
          error={list.error}
          onRetry={list.reload}
          onRowClick={setSelected}
          rowClassName={(a) => cn("border-l-4", EDGE[a.severity])}
          emptyTitle="No alerts match these filters"
          emptyHint="Alerts are created automatically when a detection rule is triggered."
        />
        <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      </Panel>
      {selected && (
        <AlertDetail
          alert={selected}
          isAdmin={isAdmin}
          onClose={close}
          onChanged={(a) => { setSelected(a); list.replaceItem((x) => x.id === a.id, a); }}
        />
      )}
    </>
  );
}
