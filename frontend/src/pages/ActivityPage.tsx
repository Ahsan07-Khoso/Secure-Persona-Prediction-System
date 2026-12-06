import { useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { DataTable, type Column } from "../components/ui/DataTable";
import { Pagination } from "../components/ui/Pagination";
import { FilterBar, SearchInput } from "../components/ui/FilterBar";
import { FilterInput, FilterSelect } from "../components/ui/Field";
import { SeverityBadge } from "../components/domain/StatusBadges";
import { UserCell } from "../components/domain/UserCell";
import { activityApi } from "../api/activityApi";
import { usePaginatedList } from "../hooks/usePaginatedList";
import { useAuth } from "../context/AuthContext";
import { ACTIVITY_ACTIONS, ACTIVITY_SEVERITIES, PAGE_SIZE } from "../utils/constants";
import { cn } from "../utils/cn";
import { formatDateTime, humanize } from "../utils/format";
import type { ActivityLog } from "../types/models";

export default function ActivityPage() {
  const { isAdmin } = useAuth();
  const [searchParams] = useSearchParams();
  const list = usePaginatedList(activityApi.list, {
    search: "",
    action: searchParams.get("action") ?? "",
    severity: searchParams.get("severity") ?? "",
    date_from: "",
    date_to: "",
    ordering: "-timestamp",
  });

  const columns: Column<ActivityLog>[] = [
    { key: "time", header: "Timestamp", render: (a) => <time dateTime={a.timestamp} className="whitespace-nowrap">{formatDateTime(a.timestamp)}</time> },
    { key: "user", header: "User", render: (a) => <UserCell user={a.user} /> },
    { key: "action", header: "Action", render: (a) => <span className="whitespace-nowrap font-medium">{humanize(a.action)}</span> },
    { key: "description", header: "Description", className: "max-w-xs", render: (a) => <span className="text-ink-soft">{a.description}</span> },
    { key: "ip", header: "IP", hideBelow: "lg", render: (a) => <span className="font-mono text-xs">{a.ip_address ?? "—"}</span> },
    {
      key: "endpoint", header: "Endpoint", hideBelow: "xl",
      render: (a) => a.endpoint ? <span className="font-mono text-xs text-ink-muted">{a.http_method} {a.endpoint}</span> : <span className="text-ink-muted">—</span>,
    },
    {
      key: "status", header: "Status", hideBelow: "md",
      render: (a) => a.status_code ? (
        <span className={cn("tabular-nums", a.status_code >= 400 ? "text-severity-high" : "text-ink-soft")}>{a.status_code}</span>
      ) : <span className="text-ink-muted">—</span>,
    },
    { key: "severity", header: "Severity", render: (a) => <SeverityBadge severity={a.severity} /> },
  ];

  return (
    <>
      <PageHeader
        title="Activity"
        description={isAdmin
          ? "Every recorded action across the system. Records are append-only and can't be edited."
          : "Your recorded actions, including sign-ins, file access and predictions."}
      />
      <Panel>
        <FilterBar onReset={list.resetFilters}>
          <SearchInput value={String(list.filters.search)} onChange={(v) => list.setFilter("search", v)} placeholder={isAdmin ? "User, IP or description" : "Description or IP"} />
          <FilterSelect label="Action" value={String(list.filters.action)} onChange={(e) => list.setFilter("action", e.target.value)}>
            <option value="">All actions</option>
            {ACTIVITY_ACTIONS.map((a) => <option key={a} value={a}>{humanize(a)}</option>)}
          </FilterSelect>
          <FilterSelect label="Severity" value={String(list.filters.severity)} onChange={(e) => list.setFilter("severity", e.target.value)}>
            <option value="">Any severity</option>
            {ACTIVITY_SEVERITIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </FilterSelect>
          <FilterInput label="From" type="date" value={String(list.filters.date_from)} onChange={(e) => list.setFilter("date_from", e.target.value)} />
          <FilterInput label="To" type="date" value={String(list.filters.date_to)} onChange={(e) => list.setFilter("date_to", e.target.value)} />
        </FilterBar>
        <DataTable
          caption="Activity log"
          columns={columns}
          rows={list.items}
          rowKey={(a) => a.id}
          loading={list.loading}
          error={list.error}
          onRetry={list.reload}
          emptyTitle="No activity matches these filters"
          rowClassName={(a) => (a.severity === "CRITICAL" || a.severity === "HIGH" ? "bg-severity-high/[0.04]" : undefined)}
        />
        <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      </Panel>
    </>
  );
}
