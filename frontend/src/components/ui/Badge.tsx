import type { ReactNode } from "react";
import { cn } from "../../utils/cn";

export type BadgeTone = "neutral" | "brand" | "positive" | "low" | "medium" | "high" | "critical";

// Pill badges from the prototype: low = green, medium = amber, high = red; critical is solid red.
const TONES: Record<BadgeTone, string> = {
  neutral: "bg-slate-100 text-slate-600 dark:bg-slate-700/60 dark:text-slate-200",
  brand: "bg-blue-100 text-blue-700 dark:bg-blue-500/20 dark:text-blue-200",
  positive: "bg-green-100 text-green-700 dark:bg-green-500/20 dark:text-green-300",
  low: "bg-green-100 text-green-600 dark:bg-green-500/20 dark:text-green-300",
  medium: "bg-amber-100 text-amber-600 dark:bg-amber-500/20 dark:text-amber-300",
  high: "bg-red-100 text-red-600 dark:bg-red-500/20 dark:text-red-300",
  critical: "bg-red-600 text-white",
};

export function Badge({ tone = "neutral", children, className }: { tone?: BadgeTone; children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-bold", TONES[tone], className)}>
      {children}
    </span>
  );
}
