import { useState } from "react";
import { Link } from "react-router-dom";
import { BellRing, BrainCircuit, FolderLock, ShieldAlert, UserCheck, Users } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/StateViews";
import { StatCard } from "../components/domain/StatCard";
import { SeverityStrip } from "../components/domain/SeverityStrip";
import { AlertStatusBadge, SeverityBadge } from "../components/domain/StatusBadges";
import { ChartPanel } from "../components/charts/ChartPanel";
import { CategoryBarChart, DonutChart, TrendChart } from "../components/charts/Charts";
import { dashboardApi } from "../api/dashboardApi";
import { alertApi } from "../api/alertApi";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../context/AuthContext";
import { formatRelative, humanize } from "../utils/format";
import type { Severity } from "../types/models";

const RANGES = [7, 30, 90] as const;
const SEVERITY_COLOR: Record<Severity, string> = { LOW: "#22c55e", MEDIUM: "#f59e0b", HIGH: "#ef4444", CRITICAL: "#991b1b" };

export default function DashboardPage() {
  const { isAdmin } = useAuth();
  const [days, setDays] = useState<(typeof RANGES)[number]>(30);

  const summary = useAsync(() => dashboardApi.summary(), []);
  const alertStats = useAsync(() => alertApi.stats(), []);
  const charts = useAsync(() => dashboardApi.charts(days), [days]);
  const recentActivity = useAsync(() => dashboardApi.recentActivity(), []);
  const recentAlerts = useAsync(() => dashboardApi.recentAlerts(), []);

  const s = summary.data;
  const personal = s?.scope === "personal";
  const c = charts.data;

  return (
    <>
      <PageHeader
        title={isAdmin ? "Admin Dashboard" : "User Dashboard"}
        description={isAdmin ? "Monitor users, system alerts, secure files, suspicious behavior, and risk analytics." : "View your files, activity, alerts, and persona prediction summary."}
        actions={
          <div role="group" aria-label="Chart period" className="inline-flex gap-1 rounded-xl border border-line bg-surface p-1 shadow-card">
            {RANGES.map((r) => (
              <button
                key={r}
                type="button"
                aria-pressed={days === r}
                onClick={() => setDays(r)}
                className={days === r ? "gradient-active rounded-[10px] px-3.5 py-1.5 text-sm font-bold text-white shadow-glow" : "rounded-[10px] px-3.5 py-1.5 text-sm font-semibold text-ink-soft hover:bg-subtle hover:text-ink"}
              >
                {r} days
              </button>
            ))}
          </div>
        }
      />

      {alertStats.data && <div className="mb-5"><SeverityStrip counts={alertStats.data.open_by_severity} /></div>}

      {summary.error ? (
        <Panel><ErrorState error={summary.error} onRetry={summary.reload} /></Panel>
      ) : !s ? (
        <LoadingState />
      ) : (
        <div className="grid grid-cols-[repeat(auto-fit,minmax(230px,1fr))] gap-[18px]">
          {!personal && <StatCard delayIndex={1} label="Total users" value={s.total_users} icon={<Users className="h-5 w-5" />} to="/admin/users" />}
          {!personal && <StatCard delayIndex={2} label="Active users (24 h)" value={s.active_users} icon={<UserCheck className="h-5 w-5" />} />}
          <StatCard delayIndex={3} label={personal ? "Your predictions" : "Predictions"} value={s.total_predictions} icon={<BrainCircuit className="h-5 w-5" />} to="/predictions" />
          <StatCard delayIndex={4} label="Open alerts" value={s.open_alerts} icon={<BellRing className="h-5 w-5" />} to="/alerts?status=NEW" emphasis />
          <StatCard delayIndex={5} label="Suspicious activities" value={s.suspicious_activities} icon={<ShieldAlert className="h-5 w-5" />} to="/activity?severity=HIGH" emphasis note="High or critical severity" />
          <StatCard delayIndex={6} label={personal ? "Your files" : "Protected files"} value={s.protected_files} icon={<FolderLock className="h-5 w-5" />} to="/files" />
        </div>
      )}

      <div className="mt-[22px] grid grid-cols-1 gap-5 xl:grid-cols-[2fr_1fr]">
        {charts.error ? (
          <Panel className="xl:col-span-2"><ErrorState error={charts.error} onRetry={charts.reload} /></Panel>
        ) : !c ? (
          <Panel className="xl:col-span-2"><LoadingState label="Loading charts…" /></Panel>
        ) : (
          <>
            <ChartPanel title="Activity trend" description="All recorded actions per day" empty={c.activity_trend.every((d) => d.count === 0)}>
              <TrendChart data={c.activity_trend} name="Actions" />
            </ChartPanel>
            <ChartPanel title="Persona distribution" description="Share of predictions per persona" empty={c.persona_distribution.length === 0}>
              <DonutChart data={c.persona_distribution.map((p) => ({ name: p.label, value: p.count, color: p.color }))} />
            </ChartPanel>
            <ChartPanel title="Prediction statistics" description="Predictions made per day" empty={c.prediction_trend.every((d) => d.count === 0)}>
              <TrendChart data={c.prediction_trend} name="Predictions" color="#10b981" />
            </ChartPanel>
            <ChartPanel title="Alerts by severity" description="All alerts in this period" empty={c.alerts_by_severity.every((d) => d.count === 0)}>
              <CategoryBarChart name="Alerts" data={c.alerts_by_severity.map((d) => ({ label: humanize(d.severity), count: d.count, color: SEVERITY_COLOR[d.severity] }))} />
            </ChartPanel>
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-2 xl:col-span-2">
              <ChartPanel title="Security events" description="Detected events by type" empty={c.security_events_by_type.length === 0}>
                <CategoryBarChart horizontal name="Events" data={c.security_events_by_type.map((d) => ({ label: humanize(d.event_type), count: d.count, color: "#ef4444" }))} />
              </ChartPanel>
              <ChartPanel title="User activity" description="Actions by type" empty={c.activity_by_action.length === 0}>
                <CategoryBarChart horizontal name="Actions" data={c.activity_by_action.map((d) => ({ label: humanize(d.action), count: d.count }))} />
              </ChartPanel>
            </div>
          </>
        )}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2">
        <Panel title={isAdmin ? "Recent Activity Logs" : "My Recent Activity"} actions={<Link to="/activity" className="text-sm font-semibold text-brand hover:underline">View all</Link>} bodyClassName="p-0">
          {recentActivity.error ? <ErrorState error={recentActivity.error} onRetry={recentActivity.reload} />
            : !recentActivity.data ? <LoadingState />
            : recentActivity.data.length === 0 ? <EmptyState title="No activity yet" />
            : (
              <ul className="divide-y divide-line">
                {recentActivity.data.map((a) => (
                  <li key={a.id} className="flex items-start gap-3 px-[22px] py-3.5 transition-colors hover:bg-hover">
                    <SeverityBadge severity={a.severity} />
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-ink-strong">{humanize(a.action)}{a.user && <span className="font-normal text-ink-muted"> · {a.user.username}</span>}</p>
                      <p className="truncate text-sm text-ink-muted">{a.description}</p>
                    </div>
                    <time dateTime={a.timestamp} className="shrink-0 text-xs text-ink-muted">{formatRelative(a.timestamp)}</time>
                  </li>
                ))}
              </ul>
            )}
        </Panel>
        <Panel title={isAdmin ? "Recent Threat Alerts" : "My Recent Alerts"} actions={<Link to="/alerts" className="text-sm font-semibold text-brand hover:underline">View all</Link>} bodyClassName="p-0">
          {recentAlerts.error ? <ErrorState error={recentAlerts.error} onRetry={recentAlerts.reload} />
            : !recentAlerts.data ? <LoadingState />
            : recentAlerts.data.length === 0 ? <EmptyState title="No alerts" hint="Alerts appear here when a detection rule is triggered." />
            : (
              <ul className="divide-y divide-line">
                {recentAlerts.data.map((a) => (
                  <li key={a.id}>
                    <Link to={`/alerts?open=${a.id}`} className="flex items-start gap-3 px-[22px] py-3.5 transition-colors hover:bg-hover">
                      <SeverityBadge severity={a.severity} />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-semibold text-ink-strong">{a.title}</p>
                        <p className="text-xs text-ink-muted">{formatRelative(a.created_at)}</p>
                      </div>
                      <AlertStatusBadge status={a.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
        </Panel>
      </div>
    </>
  );
}
