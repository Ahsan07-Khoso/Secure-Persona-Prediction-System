import { Badge, type BadgeTone } from "../ui/Badge";
import type { RiskBand, RiskResult } from "../../types/models";

export const BAND_TONE: Record<RiskBand, BadgeTone> = { LOW: "low", GUARDED: "brand", ELEVATED: "medium", HIGH: "high" };

/** Explainable 0–100 risk score: the number, its band and every factor that contributed. */
export function RiskSummary({ risk, compact = false }: { risk: RiskResult; compact?: boolean }) {
  const color = risk.band === "HIGH" ? "bg-red-500" : risk.band === "ELEVATED" ? "bg-amber-500" : risk.band === "GUARDED" ? "bg-blue-500" : "bg-green-500";
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <span className="text-3xl font-bold tabular-nums">{risk.score}</span>
        <span className="text-sm text-ink-muted">/ 100</span>
        <Badge tone={BAND_TONE[risk.band]}>{risk.band.charAt(0) + risk.band.slice(1).toLowerCase()}</Badge>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-subtle" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={risk.score}
           aria-label="Risk score">
        <div className={`h-full ${color}`} style={{ width: `${risk.score}%` }} />
      </div>
      {!compact && (
        risk.factors.length ? (
          <ul className="space-y-1.5 text-sm">
            {risk.factors.map((f) => (
              <li key={f.factor} className="flex justify-between gap-3">
                <span><span className="font-medium">{f.factor}</span> <span className="text-ink-muted">· {f.detail}</span></span>
                <span className={`tabular-nums font-semibold ${f.points < 0 ? "text-green-600" : "text-ink"}`}>{f.points > 0 ? "+" : ""}{f.points}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-ink-muted">No security events in the last 30 days.</p>
      )}
    </div>
  );
}
