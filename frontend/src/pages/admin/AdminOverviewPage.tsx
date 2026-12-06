import { Link } from "react-router-dom";
import { BrainCircuit, ListChecks, Radar, Users } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { ErrorState, LoadingState } from "../../components/ui/StateViews";
import { Badge } from "../../components/ui/Badge";
import { SeverityBadge } from "../../components/domain/StatusBadges";
import { dashboardApi } from "../../api/dashboardApi";
import { securityApi } from "../../api/securityApi";
import { personaApi } from "../../api/personaApi";
import { useAsync } from "../../hooks/useAsync";
import { formatDate, formatNumber } from "../../utils/format";

export default function AdminOverviewPage() {
  const summary = useAsync(() => dashboardApi.summary(), []);
  const rules = useAsync(() => securityApi.rules(), []);
  const models = useAsync(() => personaApi.models(), []);
  const active = models.data?.find((m) => m.is_active);
  const enabledRules = rules.data?.filter((r) => r.is_enabled).length ?? 0;

  return (
    <>
      <PageHeader title="Administration" description="Manage users, detection rules and persona models. All actions here are audited." />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Panel title="Users" actions={<Link to="/admin/users" className="text-sm font-medium text-brand hover:underline">Manage users</Link>}>
          {summary.error ? <ErrorState error={summary.error} onRetry={summary.reload} /> : !summary.data ? <LoadingState /> : (
            <div className="flex items-center gap-6">
              <Users className="h-8 w-8 text-ink-muted" aria-hidden />
              <dl className="flex gap-8">
                <div><dt className="text-sm text-ink-muted">Registered</dt><dd className="text-2xl font-semibold tabular-nums">{formatNumber(summary.data.total_users)}</dd></div>
                <div><dt className="text-sm text-ink-muted">Active in 24 h</dt><dd className="text-2xl font-semibold tabular-nums">{formatNumber(summary.data.active_users)}</dd></div>
              </dl>
            </div>
          )}
        </Panel>

        <Panel title="Active persona model" actions={<Link to="/admin/models" className="text-sm font-medium text-brand hover:underline">Manage models</Link>}>
          {models.error ? <ErrorState error={models.error} onRetry={models.reload} /> : !models.data ? <LoadingState /> : active ? (
            <div className="flex items-start gap-4">
              <BrainCircuit className="h-8 w-8 shrink-0 text-ink-muted" aria-hidden />
              <div className="text-sm">
                <p className="font-semibold">{active.version}</p>
                <p className="text-ink-muted">
                  {active.n_clusters} personas · trained on {formatNumber(active.trained_rows)} records · {formatDate(active.created_at)}
                </p>
                <p className="mt-1">Silhouette score: <span className="font-medium tabular-nums">{active.silhouette_score?.toFixed(3) ?? "—"}</span></p>
              </div>
            </div>
          ) : (
            <p className="text-sm text-ink-muted">No model is active. Train one with <code className="rounded bg-canvas px-1">python manage.py train_persona_model</code>, then activate it.</p>
          )}
        </Panel>

        <Panel title="Detection rules" actions={<Link to="/admin/rules" className="text-sm font-medium text-brand hover:underline">Configure rules</Link>} className="md:col-span-2">
          {rules.error ? <ErrorState error={rules.error} onRetry={rules.reload} /> : !rules.data ? <LoadingState /> : (
            <>
              <p className="mb-3 flex items-center gap-2 text-sm text-ink-muted">
                <ListChecks className="h-4 w-4" aria-hidden /> {enabledRules} of {rules.data.length} rules enabled
              </p>
              <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                {rules.data.map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-2 rounded-md border border-line px-3 py-2 text-sm">
                    <span className={r.is_enabled ? "" : "text-ink-muted line-through"}>{r.name}</span>
                    {r.is_enabled ? <SeverityBadge severity={r.severity} /> : <Badge>Off</Badge>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </Panel>

        <Panel title="Investigate" className="md:col-span-2">
          <Link to="/admin/security-events" className="flex items-center gap-3 text-sm font-medium text-brand hover:underline">
            <Radar className="h-4 w-4" aria-hidden /> Review security events raised by the detection engine
          </Link>
        </Panel>
      </div>
    </>
  );
}
