import { formatPercent } from "../../utils/format";

/**
 * Assignment certainty = 1 − d1/d2, where d1 and d2 are the distances to the nearest and
 * second-nearest cluster centres. It is NOT a probability or an accuracy figure.
 */
export function CertaintyMeter({ value }: { value: number }) {
  const clamped = Math.max(0, Math.min(1, value));
  const description =
    clamped >= 0.5 ? "Clearly inside this persona" : clamped >= 0.2 ? "Moderately close to this persona" : "Near the boundary with another persona";
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-sm text-ink-muted">Assignment certainty</span>
        <span className="text-lg font-bold tabular-nums text-ink-strong">{formatPercent(clamped)}</span>
      </div>
      <div className="mt-2 h-2.5 rounded-full bg-subtle" role="meter" aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={Math.round(clamped * 100)} aria-label="Assignment certainty">
        <div className="gradient-active h-2.5 rounded-full" style={{ width: `${clamped * 100}%` }} />
      </div>
      <p className="mt-2 text-xs text-ink-muted">
        {description}. Based on how much closer the input is to this persona's centre than to the next nearest one.
        It is not a probability.
      </p>
    </div>
  );
}
