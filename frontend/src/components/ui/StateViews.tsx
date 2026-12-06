import type { ReactNode } from "react";
import { CircleAlert, Inbox, Loader2 } from "lucide-react";
import { Button } from "./Button";
import type { ApiError } from "../../api/errors";

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-12 text-sm text-ink-muted">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden /> {label}
    </div>
  );
}

export function EmptyState({ title, hint, action, icon }: { title: string; hint?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 py-12 text-center">
      <span className="rounded-2xl bg-brand-light p-3 text-brand dark:bg-blue-500/15">{icon ?? <Inbox className="h-7 w-7" aria-hidden />}</span>
      <p className="font-bold text-ink-strong">{title}</p>
      {hint && <p className="max-w-sm text-sm text-ink-muted">{hint}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError | Error; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-2 py-12 text-center">
      <CircleAlert className="h-8 w-8 text-severity-critical" aria-hidden />
      <p className="font-bold text-ink-strong">Couldn't load this data</p>
      <p className="max-w-sm text-sm text-ink-muted">{error.message}</p>
      {onRetry && <Button variant="secondary" size="sm" className="mt-2" onClick={onRetry}>Try again</Button>}
    </div>
  );
}

/** Inline form-level error (e.g. wrong password). */
export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-3 text-sm font-medium text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
      <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <span>{message}</span>
    </div>
  );
}
