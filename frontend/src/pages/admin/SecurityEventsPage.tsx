import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { Pagination } from "../../components/ui/Pagination";
import { FilterBar, SearchInput } from "../../components/ui/FilterBar";
import { FilterInput, FilterSelect } from "../../components/ui/Field";
import { Badge } from "../../components/ui/Badge";
import { SeverityBadge } from "../../components/domain/StatusBadges";
import { UserCell } from "../../components/domain/UserCell";
import { securityApi } from "../../api/securityApi";
import { toApiError } from "../../api/errors";
import { usePaginatedList } from "../../hooks/usePaginatedList";
import { useToast } from "../../context/ToastContext";
import { EVENT_STATUSES, EVENT_TYPES, PAGE_SIZE, SEVERITIES } from "../../utils/constants";
import { formatDateTime, humanize } from "../../utils/format";
import type { EventStatus, SecurityEvent } from "../../types/models";

export default function SecurityEventsPage() {
  const toast = useToast();
  const list = usePaginatedList(securityApi.events, {
    search: "", event_type: "", severity: "", status: "", date_from: "", date_to: "", ordering: "-timestamp",
  });

  const changeStatus = async (event: SecurityEvent, status: EventStatus) => {
    try {
      const updated = await securityApi.updateEventStatus(event.id, status);
      list.replaceItem((e) => e.id === updated.id, updated);
      toast.success(`Event #${event.id} marked ${humanize(status).toLowerCase()}.`);
    } catch (err) {
      toast.error(toApiError(err).message);
    }
  };

  const columns: Column<SecurityEvent>[] = [
    { key: "time", header: "Time", render: (e) => <span className="whitespace-nowrap">{formatDateTime(e.timestamp)}</span> },
    { key: "severity", header: "Severity", render: (e) => <SeverityBadge severity={e.severity} /> },
    {
      key: "type", header: "Event",
      render: (e) => (
        <div className="min-w-[12rem]">
          <p className="font-medium">{humanize(e.event_type)}</p>
          <p className="line-clamp-2 text-xs text-ink-muted">{e.description}</p>
        </div>
      ),
    },
    { key: "user", header: "User", hideBelow: "md", render: (e) => <UserCell user={e.user} /> },
    {
      key: "hits", header: "Hits", hideBelow: "lg", className: "tabular-nums",
      render: (e) => (e.hit_count > 1 ? <span title={`Last seen ${formatDateTime(e.last_seen_at)}`}>×{e.hit_count}</span> : "1"),
    },
    { key: "resource", header: "Resource", hideBelow: "xl", render: (e) => <span className="break-all font-mono text-xs">{e.resource || "—"}</span> },
    { key: "ip", header: "Source IP", hideBelow: "lg", render: (e) => <span className="font-mono text-xs">{e.source_ip ?? "—"}</span> },
    { key: "action", header: "Action taken", hideBelow: "lg", render: (e) => <Badge tone={e.action_taken === "BLOCKED" || e.action_taken === "ACCOUNT_LOCKED" ? "critical" : "neutral"}>{humanize(e.action_taken)}</Badge> },
    {
      key: "status", header: "Status",
      render: (e) => (
        <select aria-label={`Status of event ${e.id}`} value={e.status} onChange={(ev) => changeStatus(e, ev.target.value as EventStatus)}
          className="h-9 rounded-[10px] border border-line bg-surface px-2 text-sm font-semibold">
          {EVENT_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </select>
      ),
    },
  ];

  return (
    <>
      <PageHeader title="Security events" description="Everything the detection engine recorded, including events that didn't raise an alert (such as audited access to highly confidential files)." />
      <Panel>
        <FilterBar onReset={list.resetFilters}>
          <SearchInput value={String(list.filters.search)} onChange={(v) => list.setFilter("search", v)} placeholder="User, IP, resource or description" />
          <FilterSelect label="Event type" value={String(list.filters.event_type)} onChange={(e) => list.setFilter("event_type", e.target.value)}>
            <option value="">All types</option>
            {EVENT_TYPES.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
          </FilterSelect>
          <FilterSelect label="Severity" value={String(list.filters.severity)} onChange={(e) => list.setFilter("severity", e.target.value)}>
            <option value="">Any severity</option>
            {SEVERITIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </FilterSelect>
          <FilterSelect label="Status" value={String(list.filters.status)} onChange={(e) => list.setFilter("status", e.target.value)}>
            <option value="">Any status</option>
            {EVENT_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </FilterSelect>
          <FilterInput label="From" type="date" value={String(list.filters.date_from)} onChange={(e) => list.setFilter("date_from", e.target.value)} />
          <FilterInput label="To" type="date" value={String(list.filters.date_to)} onChange={(e) => list.setFilter("date_to", e.target.value)} />
        </FilterBar>
        <DataTable caption="Security events" columns={columns} rows={list.items} rowKey={(e) => e.id} loading={list.loading}
          error={list.error} onRetry={list.reload} emptyTitle="No security events match these filters" />
        <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      </Panel>
    </>
  );
}
