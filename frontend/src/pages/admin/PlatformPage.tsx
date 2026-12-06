import { useState } from "react";
import { Building2, Globe2, Users } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { Pagination } from "../../components/ui/Pagination";
import { FilterBar, SearchInput } from "../../components/ui/FilterBar";
import { FilterSelect } from "../../components/ui/Field";
import { ConfirmDialog } from "../../components/ui/ConfirmDialog";
import { StatCard } from "../../components/domain/StatCard";
import { organizationApi } from "../../api/organizationApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { usePaginatedList } from "../../hooks/usePaginatedList";
import { useToast } from "../../context/ToastContext";
import { PAGE_SIZE } from "../../utils/constants";
import { formatDate, humanize } from "../../utils/format";
import type { Organization, OrgPlan } from "../../types/models";

const PLANS: OrgPlan[] = ["FREE", "BUSINESS", "ENTERPRISE"];

/** Platform operators: every company on this deployment, its usage, plan and status. */
export default function PlatformPage() {
  const toast = useToast();
  const summary = useAsync(() => organizationApi.platformSummary(), []);
  const list = usePaginatedList(organizationApi.platformList, { search: "", status: "", plan: "", ordering: "name" });
  const [toToggle, setToToggle] = useState<Organization | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const update = async (org: Organization, payload: Partial<Pick<Organization, "status" | "plan" | "max_users">>, message: string) => {
    setBusy(org.id);
    try {
      const saved = await organizationApi.platformUpdate(org.id, payload);
      list.replaceItem((o) => o.id === saved.id, saved);
      summary.reload();
      toast.success(message);
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };

  const changeSeats = (org: Organization) => {
    const value = window.prompt(`Seat limit for ${org.name} (0 = unlimited)`, String(org.max_users));
    if (value === null) return;
    const seats = Number(value);
    if (!Number.isInteger(seats) || seats < 0) { toast.error("Enter a whole number, 0 or more."); return; }
    void update(org, { max_users: seats }, `${org.name}: seat limit ${seats || "unlimited"}.`);
  };

  const columns: Column<Organization>[] = [
    {
      key: "name", header: "Company",
      render: (o) => (
        <span className="flex items-center gap-2.5">
          {o.logo ? <img src={o.logo} alt="" className="h-8 w-8 rounded-lg border border-line bg-white object-contain p-0.5" />
            : <span className="rounded-lg p-1.5 text-white" style={{ background: o.primary_color }}><Building2 className="h-4 w-4" aria-hidden /></span>}
          <span><strong>{o.name}</strong><span className="block text-xs text-ink-muted">{o.slug} · since {formatDate(o.created_at)}</span></span>
        </span>
      ),
    },
    { key: "members", header: "Members", className: "tabular-nums",
      render: (o) => <button type="button" className="hover:underline" onClick={() => changeSeats(o)} title="Change seat limit">
        {o.member_count} / {o.max_users || "∞"}</button> },
    {
      key: "plan", header: "Plan",
      render: (o) => (
        <select aria-label={`Plan for ${o.name}`} value={o.plan} disabled={busy === o.id}
          onChange={(e) => update(o, { plan: e.target.value as OrgPlan }, `${o.name} moved to ${humanize(e.target.value)}.`)}
          className="rounded-lg border border-line bg-surface px-2 py-1 text-sm">
          {PLANS.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}
        </select>
      ),
    },
    { key: "security", header: "Policy", hideBelow: "lg",
      render: (o) => o.require_mfa ? <Badge tone="brand">2FA required</Badge> : <span className="text-xs text-ink-muted">Default</span> },
    { key: "status", header: "Status", render: (o) => <Badge tone={o.status === "ACTIVE" ? "positive" : "high"}>{humanize(o.status)}</Badge> },
    {
      key: "actions", header: "", className: "text-right",
      render: (o) => (
        <Button size="sm" variant={o.status === "ACTIVE" ? "ghost" : "secondary"} loading={busy === o.id} onClick={() => setToToggle(o)}>
          {o.status === "ACTIVE" ? "Suspend" : "Reactivate"}
        </Button>
      ),
    },
  ];

  return (
    <>
      <PageHeader title="Platform" description="Every company using this deployment. Companies can't see each other; only platform operators see this page." />
      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Companies" value={summary.data?.organizations} icon={<Building2 className="h-5 w-5" aria-hidden />} />
        <StatCard label="Active companies" value={summary.data?.active_organizations} icon={<Globe2 className="h-5 w-5" aria-hidden />} />
        <StatCard label="Active users" value={summary.data?.users} delayIndex={2}
          note={summary.data ? `${summary.data.users_without_organization} without a company (operators)` : undefined}
          icon={<Users className="h-5 w-5" aria-hidden />} />
      </div>
      <Panel>
        <FilterBar onReset={list.resetFilters}>
          <SearchInput value={String(list.filters.search)} onChange={(v) => list.setFilter("search", v)} placeholder="Company name" />
          <FilterSelect label="Status" value={String(list.filters.status)} onChange={(e) => list.setFilter("status", e.target.value)}>
            <option value="">Any status</option>
            <option value="ACTIVE">Active</option>
            <option value="SUSPENDED">Suspended</option>
          </FilterSelect>
          <FilterSelect label="Plan" value={String(list.filters.plan)} onChange={(e) => list.setFilter("plan", e.target.value)}>
            <option value="">Any plan</option>
            {PLANS.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}
          </FilterSelect>
        </FilterBar>
        <DataTable caption="Companies" columns={columns} rows={list.items} rowKey={(o) => o.id} loading={list.loading}
          error={list.error} onRetry={list.reload} emptyTitle="No companies yet" emptyHint="Companies appear here when they register." />
        <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      </Panel>
      <ConfirmDialog open={toToggle !== null} danger={toToggle?.status === "ACTIVE"}
        title={toToggle?.status === "ACTIVE" ? `Suspend ${toToggle?.name}?` : `Reactivate ${toToggle?.name}?`}
        confirmLabel={toToggle?.status === "ACTIVE" ? "Suspend" : "Reactivate"}
        body={toToggle?.status === "ACTIVE"
          ? "Every member is signed out immediately and can't sign in until you reactivate the company. No data is deleted."
          : "Members will be able to sign in again."}
        onConfirm={() => {
          const org = toToggle;
          setToToggle(null);
          if (org) void update(org, { status: org.status === "ACTIVE" ? "SUSPENDED" : "ACTIVE" },
            org.status === "ACTIVE" ? `${org.name} suspended.` : `${org.name} reactivated.`);
        }}
        onCancel={() => setToToggle(null)} />
    </>
  );
}
