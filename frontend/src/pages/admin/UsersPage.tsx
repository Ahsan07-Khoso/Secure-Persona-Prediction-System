import { useState } from "react";
import { Activity, KeyRound, LockOpen, LogOut, ShieldCheck, SlidersHorizontal } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { Modal } from "../../components/ui/Modal";
import { ConfirmDialog } from "../../components/ui/ConfirmDialog";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { Pagination } from "../../components/ui/Pagination";
import { FilterBar, SearchInput } from "../../components/ui/FilterBar";
import { FilterSelect, SelectField, TextField } from "../../components/ui/Field";
import { Badge } from "../../components/ui/Badge";
import { ErrorState, LoadingState } from "../../components/ui/StateViews";
import { ActiveBadge, RoleBadge } from "../../components/domain/StatusBadges";
import { userApi } from "../../api/userApi";
import { securityApi } from "../../api/securityApi";
import { toApiError } from "../../api/errors";
import { usePaginatedList } from "../../hooks/usePaginatedList";
import { useAsync } from "../../hooks/useAsync";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { PAGE_SIZE, ROLES } from "../../utils/constants";
import { formatDate, formatDateTime, formatNumber, fullName } from "../../utils/format";
import type { Clearance, Role, User } from "../../types/models";

type PendingChange =
  | { user: User; kind: "role"; role: Role }
  | { user: User; kind: "active"; active: boolean }
  | { user: User; kind: "unlock" }
  | { user: User; kind: "sessions" }
  | { user: User; kind: "mfa" };

const CLEARANCES: { value: Clearance; label: string }[] = [
  { value: "PUBLIC", label: "Public only" },
  { value: "INTERNAL", label: "Internal (default)" },
  { value: "CONFIDENTIAL", label: "Confidential" },
];

/** Attribute-based access: department + clearance decide which shared files a user can open. */
function AccessDialog({ user, onClose, onSaved }: { user: User; onClose: () => void; onSaved: (u: User) => void }) {
  const toast = useToast();
  const [department, setDepartment] = useState(user.department);
  const [clearance, setClearance] = useState<Clearance>(user.clearance);
  const [error, setError] = useState<string | undefined>();
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    try {
      const updated = await userApi.update(user.id, { department: department.trim(), clearance });
      onSaved(updated);
      toast.success(`Access updated for ${updated.username}.`);
      onClose();
    } catch (err) {
      const e = toApiError(err);
      setError(e.fieldErrors.department ?? e.message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal open title={`Access attributes: ${user.username}`} onClose={onClose}
           footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={save} loading={saving}>Save</Button></>}>
      <div className="space-y-4">
        <TextField label="Department" value={department} onChange={(e) => setDepartment(e.target.value)} error={error}
                   hint="Files shared with this department become visible to the user (subject to clearance)." placeholder="e.g. Sales" />
        <SelectField label="Clearance" value={clearance} onChange={(e) => setClearance(e.target.value as Clearance)}
                     hint="Confidential clearance lets the user open confidential files shared with their department.">
          {CLEARANCES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </SelectField>
      </div>
    </Modal>
  );
}

function BehaviorDialog({ user, onClose }: { user: User; onClose: () => void }) {
  const profile = useAsync(() => securityApi.userBehavior(user.id), [user.id]);
  const p = profile.data;
  return (
    <Modal open title={`Behaviour: ${user.username}`} onClose={onClose}>
      {profile.error ? <ErrorState error={profile.error} onRetry={profile.reload} /> : !p ? <LoadingState /> : (
        <div className="space-y-4 text-sm">
          <p className="text-ink-muted">Indicators for the last {p.window_hours} hours.</p>
          <dl className="grid grid-cols-2 gap-3">
            {Object.entries(p.indicators).map(([k, v]) => (
              <div key={k} className="rounded-md bg-canvas px-3 py-2">
                <dt className="text-xs text-ink-muted">{k.replace(/_/g, " ")}</dt>
                <dd className="text-lg font-semibold tabular-nums">{formatNumber(v)}</dd>
              </div>
            ))}
          </dl>
          <p>
            Anomaly score (z-score vs. this user's own 14-day baseline):{" "}
            <span className="font-semibold tabular-nums">{p.anomaly_score === null ? "not enough history yet" : p.anomaly_score.toFixed(2)}</span>
          </p>
          {p.flags.length > 0 && (
            <ul className="list-disc space-y-1 pl-5 text-severity-high">{p.flags.map((f) => <li key={f}>{f}</li>)}</ul>
          )}
        </div>
      )}
    </Modal>
  );
}

export default function UsersPage() {
  const { user: me } = useAuth();
  const toast = useToast();
  const list = usePaginatedList(userApi.list, { search: "", role: "", is_active: "", ordering: "-date_joined" });
  const [pending, setPending] = useState<PendingChange | null>(null);
  const [saving, setSaving] = useState(false);
  const [behaviorUser, setBehaviorUser] = useState<User | null>(null);
  const [accessUser, setAccessUser] = useState<User | null>(null);

  const apply = async () => {
    if (!pending) return;
    setSaving(true);
    try {
      const updated =
        pending.kind === "role" ? await userApi.update(pending.user.id, { role: pending.role })
        : pending.kind === "active" ? await userApi.update(pending.user.id, { is_active: pending.active })
        : pending.kind === "sessions" ? await userApi.revokeSessions(pending.user.id)
        : pending.kind === "mfa" ? await userApi.resetMfa(pending.user.id)
        : await userApi.unlock(pending.user.id);
      list.replaceItem((u) => u.id === updated.id, updated);
      toast.success(`${updated.username} updated.`);
      setPending(null);
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setSaving(false);
    }
  };

  const describe = (p: PendingChange) =>
    p.kind === "role" ? `Change ${p.user.username}'s role to ${p.role === "ADMIN" ? "Admin" : "User"}?`
    : p.kind === "active" ? `${p.active ? "Reactivate" : "Deactivate"} ${p.user.username}?`
    : p.kind === "sessions" ? `Sign ${p.user.username} out of every device? Their open sessions stop working immediately.`
    : p.kind === "mfa" ? `Turn off two-factor authentication for ${p.user.username}? Only do this after confirming their identity (e.g. lost phone).`
    : `Unlock ${p.user.username}?`;

  const columns: Column<User>[] = [
    {
      key: "user", header: "User",
      render: (u) => (
        <div>
          <p className="font-medium">{fullName(u)}{u.id === me?.id && <span className="ml-1 text-xs text-ink-muted">(you)</span>}</p>
          <p className="text-xs text-ink-muted">{u.username} · {u.email}</p>
        </div>
      ),
    },
    {
      key: "role", header: "Role",
      render: (u) => u.id === me?.id ? <RoleBadge role={u.role} /> : (
        <select
          aria-label={`Role for ${u.username}`}
          value={u.role}
          onChange={(e) => setPending({ user: u, kind: "role", role: e.target.value as Role })}
          className="h-9 rounded-[10px] border border-line bg-surface px-2 text-sm font-semibold"
        >
          {ROLES.map((r) => <option key={r} value={r}>{r === "ADMIN" ? "Admin" : "User"}</option>)}
        </select>
      ),
    },
    { key: "status", header: "Status", render: (u) => <ActiveBadge active={u.is_active} locked={u.is_locked} /> },
    {
      key: "security", header: "Security", hideBelow: "md",
      render: (u) => (
        <div className="flex flex-wrap gap-1">
          {u.email_verified ? <Badge tone="positive">Verified</Badge> : <Badge tone="medium">Unverified</Badge>}
          {u.mfa_enabled && <Badge tone="brand"><ShieldCheck className="h-3 w-3" aria-hidden /> 2FA</Badge>}
          {u.social_providers.map((p) => <Badge key={p}>{p}</Badge>)}
        </div>
      ),
    },
    {
      key: "access", header: "Access", hideBelow: "lg",
      render: (u) => (
        <div className="text-xs">
          <p className="font-semibold">{u.department || "No department"}</p>
          <p className="text-ink-muted">{u.clearance.toLowerCase()} clearance</p>
        </div>
      ),
    },
    { key: "last", header: "Last sign-in", hideBelow: "lg", render: (u) => <span className="whitespace-nowrap">{formatDateTime(u.last_login)}</span> },
    { key: "joined", header: "Joined", hideBelow: "xl", render: (u) => formatDate(u.created_at) },
    {
      key: "actions", header: "Actions", className: "text-right",
      render: (u) => (
        <div className="flex flex-wrap justify-end gap-1">
          <Button variant="ghost" size="sm" icon={<Activity className="h-4 w-4" aria-hidden />} onClick={() => setBehaviorUser(u)}>Behaviour</Button>
          <Button variant="ghost" size="sm" icon={<SlidersHorizontal className="h-4 w-4" aria-hidden />} onClick={() => setAccessUser(u)}>Access</Button>
          {u.id !== me?.id && (
            <Button variant="ghost" size="sm" icon={<LogOut className="h-4 w-4" aria-hidden />} onClick={() => setPending({ user: u, kind: "sessions" })}>Sign out</Button>
          )}
          {u.mfa_enabled && u.id !== me?.id && (
            <Button variant="ghost" size="sm" icon={<KeyRound className="h-4 w-4" aria-hidden />} onClick={() => setPending({ user: u, kind: "mfa" })}>Reset 2FA</Button>
          )}
          {u.is_locked && <Button variant="ghost" size="sm" icon={<LockOpen className="h-4 w-4" aria-hidden />} onClick={() => setPending({ user: u, kind: "unlock" })}>Unlock</Button>}
          {u.id !== me?.id && (
            <Button variant="ghost" size="sm" onClick={() => setPending({ user: u, kind: "active", active: !u.is_active })}>
              {u.is_active ? "Deactivate" : "Reactivate"}
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader title="Users" description="Change roles and access attributes, deactivate or unlock accounts, sign users out, and reset two-factor for lost phones. You can't change your own role or status." />
      <Panel>
        <FilterBar onReset={list.resetFilters}>
          <SearchInput value={String(list.filters.search)} onChange={(v) => list.setFilter("search", v)} placeholder="Name, username or email" />
          <FilterSelect label="Role" value={String(list.filters.role)} onChange={(e) => list.setFilter("role", e.target.value)}>
            <option value="">Any role</option>
            {ROLES.map((r) => <option key={r} value={r}>{r === "ADMIN" ? "Admin" : "User"}</option>)}
          </FilterSelect>
          <FilterSelect label="Status" value={String(list.filters.is_active)} onChange={(e) => list.setFilter("is_active", e.target.value)}>
            <option value="">Any status</option>
            <option value="true">Active</option>
            <option value="false">Deactivated</option>
          </FilterSelect>
        </FilterBar>
        <DataTable caption="Users" columns={columns} rows={list.items} rowKey={(u) => u.id} loading={list.loading}
          error={list.error} onRetry={list.reload} emptyTitle="No users match these filters" />
        <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      </Panel>
      <ConfirmDialog
        open={pending !== null}
        title="Confirm change"
        body={pending ? describe(pending) : ""}
        confirmLabel="Confirm"
        danger={(pending?.kind === "active" && !pending.active) || pending?.kind === "mfa"}
        loading={saving}
        onConfirm={apply}
        onCancel={() => setPending(null)}
      />
      {behaviorUser && <BehaviorDialog user={behaviorUser} onClose={() => setBehaviorUser(null)} />}
      {accessUser && (
        <AccessDialog user={accessUser} onClose={() => setAccessUser(null)}
                      onSaved={(u) => list.replaceItem((x) => x.id === u.id, u)} />
      )}
    </>
  );
}
