import { Link } from "react-router-dom";
import type { Severity } from "../../types/models";
import { SEVERITIES } from "../../utils/constants";
import { humanize } from "../../utils/format";

const FILL: Record<Severity, string> = {
  LOW: "bg-green-500",
  MEDIUM: "bg-amber-500",
  HIGH: "bg-red-500",
  CRITICAL: "bg-red-800",
};

/**
 * The dashboard's focal element: unresolved alerts as one proportional bar, most severe first.
 * Each segment links to the Alerts page pre-filtered by that severity.
 */
export function SeverityStrip({ counts }: { counts: Record<Severity, number> }) {
  const ordered = [...SEVERITIES].reverse();
  const total = ordered.reduce((sum, s) => sum + (counts[s] ?? 0), 0);

  return (
    <section aria-labelledby="posture-heading" className="card p-[22px] animate-fade-up">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="posture-heading" className="text-lg font-bold">Unresolved alerts</h3>
        <p className="text-sm text-ink-muted">
          {total === 0 ? "Nothing needs attention." : `${total} alert${total === 1 ? "" : "s"} waiting for review`}
        </p>
      </div>
      <div className="mt-4 flex h-3.5 w-full overflow-hidden rounded-full bg-subtle" role="img"
        aria-label={ordered.map((s) => `${humanize(s)}: ${counts[s] ?? 0}`).join(", ")}>
        {total > 0 && ordered.map((s) =>
          counts[s] ? <div key={s} className={FILL[s]} style={{ width: `${(counts[s] / total) * 100}%` }} /> : null,
        )}
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {ordered.map((s) => (
          <li key={s}>
            <Link to={`/alerts?severity=${s}&status=NEW`} className="group flex items-center gap-2 text-sm">
              <span className={`h-2.5 w-2.5 rounded-sm ${FILL[s]}`} aria-hidden />
              <span className="text-ink-soft group-hover:text-ink group-hover:underline">{humanize(s)}</span>
              <span className="ml-auto font-bold tabular-nums text-ink-strong">{counts[s] ?? 0}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
