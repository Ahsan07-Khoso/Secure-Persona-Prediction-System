import { useState } from "react";
import { Laptop, LogOut } from "lucide-react";
import { Panel } from "../ui/Panel";
import { Button } from "../ui/Button";
import { Badge } from "../ui/Badge";
import { ErrorState, LoadingState } from "../ui/StateViews";
import { authApi } from "../../api/authApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { useToast } from "../../context/ToastContext";
import { formatRelative } from "../../utils/format";

function describe(agent: string): string {
  const browser = /Edg\//.test(agent) ? "Edge" : /Chrome\//.test(agent) ? "Chrome" : /Firefox\//.test(agent) ? "Firefox"
    : /Safari\//.test(agent) ? "Safari" : "Browser";
  const os = /Windows/.test(agent) ? "Windows" : /Android/.test(agent) ? "Android" : /iPhone|iPad/.test(agent) ? "iOS"
    : /Mac OS X/.test(agent) ? "macOS" : /Linux/.test(agent) ? "Linux" : "";
  return agent ? `${browser}${os ? ` on ${os}` : ""}` : "Unknown device";
}

/** Signed-in devices. Signing one out takes effect immediately (its access token stops working). */
export function SessionsPanel() {
  const toast = useToast();
  const sessions = useAsync(() => authApi.sessions(), []);
  const [busy, setBusy] = useState<number | "others" | null>(null);

  const revoke = async (id: number | "others") => {
    setBusy(id);
    try {
      if (id === "others") await authApi.revokeOtherSessions();
      else await authApi.revokeSession(id);
      toast.success(id === "others" ? "Signed out of every other device." : "Device signed out.");
      sessions.reload();
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };

  const others = (sessions.data ?? []).filter((s) => !s.is_current).length;
  return (
    <Panel
      title="Active sessions"
      description="Devices signed in to your account."
      actions={others > 0 ? <Button size="sm" variant="secondary" loading={busy === "others"} onClick={() => revoke("others")}>Sign out others</Button> : undefined}
    >
      {sessions.error ? <ErrorState error={sessions.error} onRetry={sessions.reload} /> : !sessions.data ? <LoadingState /> : (
        <ul className="divide-y divide-line">
          {sessions.data.map((s) => (
            <li key={s.id} className="flex items-center justify-between gap-3 py-3">
              <div className="flex min-w-0 items-start gap-3">
                <Laptop className="mt-0.5 h-5 w-5 shrink-0 text-ink-muted" aria-hidden />
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold">
                    {describe(s.user_agent)} {s.is_current && <Badge tone="brand" className="ml-1">This device</Badge>}
                  </p>
                  <p className="text-xs text-ink-muted">
                    {s.ip_address ?? "unknown IP"} · signed in with {s.method} · active {formatRelative(s.last_seen_at)}
                  </p>
                </div>
              </div>
              {!s.is_current && (
                <Button size="sm" variant="ghost" icon={<LogOut className="h-4 w-4" aria-hidden />}
                        loading={busy === s.id} onClick={() => revoke(s.id)}>Sign out</Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
