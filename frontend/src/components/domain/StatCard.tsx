import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "../../utils/cn";
import { formatNumber } from "../../utils/format";

interface StatCardProps {
  label: string;
  value: number | null | undefined;
  icon?: ReactNode;
  to?: string;
  emphasis?: boolean;
  note?: string;
  delayIndex?: number;
}

/** Prototype stat card: muted title, large bold number, short subtitle, lifts on hover. */
export function StatCard({ label, value, icon, to, emphasis, note, delayIndex = 0 }: StatCardProps) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <h4 className="text-[15px] font-semibold text-ink-muted">{label}</h4>
        {icon && <span className="rounded-xl bg-brand-light p-2 text-brand dark:bg-blue-500/15" aria-hidden>{icon}</span>}
      </div>
      <p className={cn("mt-2.5 text-[30px] font-bold leading-none tabular-nums", emphasis && value ? "text-severity-high" : "text-ink-strong")}>
        {formatNumber(value)}
      </p>
      {note && <p className="mt-2 text-sm text-ink-muted">{note}</p>}
    </>
  );
  const classes = "card block p-[22px] animate-fade-up transition duration-300 ease-out hover:-translate-y-1.5 hover:shadow-topbar";
  const style = { animationDelay: `${delayIndex * 60}ms` };
  return to ? (
    <Link to={to} className={cn(classes, "focus-visible:border-brand")} style={style}>{body}</Link>
  ) : (
    <div className={classes} style={style}>{body}</div>
  );
}
