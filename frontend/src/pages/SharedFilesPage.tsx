import { useState } from "react";
import { Ban, Download, Inbox, Send, ShieldCheck } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { Button } from "../components/ui/Button";
import { Badge, type BadgeTone } from "../components/ui/Badge";
import { DataTable, type Column } from "../components/ui/DataTable";
import { Pagination } from "../components/ui/Pagination";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { SensitivityBadge } from "../components/domain/StatusBadges";
import { fileApi } from "../api/fileApi";
import { toApiError } from "../api/errors";
import { usePaginatedList } from "../hooks/usePaginatedList";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { PAGE_SIZE } from "../utils/constants";
import { formatBytes, formatDateTime, humanize } from "../utils/format";
import type { FileShare, ShareStatus } from "../types/models";
import { cn } from "../utils/cn";

type Box = "received" | "sent" | "all";
const STATUS_TONE: Record<ShareStatus, BadgeTone> = {
  ACTIVE: "positive", REVOKED: "high", EXPIRED: "neutral", USED_UP: "neutral", FILE_DELETED: "neutral",
};

function limits(s: FileShare) {
  const parts = [];
  parts.push(s.max_downloads ? `${s.download_count}/${s.max_downloads} downloads` : `${s.download_count} download${s.download_count === 1 ? "" : "s"}`);
  if (s.expires_at) parts.push(`until ${formatDateTime(s.expires_at)}`);
  return parts.join(" · ");
}

function ShareList({ box }: { box: Box }) {
  const toast = useToast();
  const list = usePaginatedList(fileApi.shares, { box, ordering: "-created_at" });
  const [busy, setBusy] = useState<number | null>(null);
  const [toRevoke, setToRevoke] = useState<FileShare | null>(null);

  const download = async (s: FileShare) => {
    setBusy(s.id);
    try {
      await fileApi.downloadShared(s);
      list.reload();
    } catch (err) {
      toast.error(toApiError(err).message);
      list.reload();
    } finally {
      setBusy(null);
    }
  };

  const revoke = async () => {
    if (!toRevoke) return;
    setBusy(toRevoke.id);
    try {
      const updated = await fileApi.revokeShare(toRevoke.id);
      list.replaceItem((x) => x.id === updated.id, updated);
      toast.success(`${toRevoke.recipient.name} can no longer open ${toRevoke.file.original_filename}.`);
      setToRevoke(null);
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(null);
    }
  };

  const columns: Column<FileShare>[] = [
    {
      key: "file", header: "File",
      render: (s) => (
        <div className="min-w-[12rem]">
          <p className="break-all font-semibold text-ink-strong">{s.file.original_filename}</p>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <SensitivityBadge level={s.file.sensitivity} />
            {s.file.encrypted && <Badge tone="positive"><ShieldCheck className="h-3 w-3" aria-hidden /> Encrypted</Badge>}
            <span className="text-xs text-ink-muted">{formatBytes(s.file.size_bytes)}</span>
          </div>
          {s.message && <p className="mt-1 line-clamp-2 text-xs italic text-ink-soft">“{s.message}”</p>}
        </div>
      ),
    },
    box === "sent"
      ? { key: "to", header: "Sent to", render: (s) => <span><strong>{s.recipient.name}</strong><br /><span className="text-xs text-ink-muted">{s.recipient.department || "—"}</span></span> }
      : { key: "from", header: box === "all" ? "From → To" : "From",
          render: (s) => <span><strong>{s.sender.name}</strong>{box === "all" && <> → <strong>{s.recipient.name}</strong></>}</span> },
    { key: "when", header: "Shared", hideBelow: "md", render: (s) => <span className="whitespace-nowrap">{formatDateTime(s.created_at)}</span> },
    { key: "use", header: "Access", hideBelow: "lg", render: (s) => (
        <span className="text-xs text-ink-soft">{limits(s)}{box !== "received" && <><br />{s.first_opened_at ? `Opened ${formatDateTime(s.first_opened_at)}` : "Not opened yet"}</>}</span>) },
    { key: "status", header: "Status", render: (s) => <Badge tone={STATUS_TONE[s.status]}>{humanize(s.status)}</Badge> },
    {
      key: "actions", header: "Actions", className: "text-right",
      render: (s) => (
        <div className="flex justify-end gap-1">
          {box === "received" && s.status === "ACTIVE" && (
            <Button size="sm" variant="ghost" loading={busy === s.id} aria-label={`Download ${s.file.original_filename}`}
              icon={<Download className="h-4 w-4" aria-hidden />} onClick={() => download(s)} />
          )}
          {box !== "received" && s.status === "ACTIVE" && (
            <Button size="sm" variant="ghost" aria-label={`Revoke access of ${s.recipient.name}`}
              icon={<Ban className="h-4 w-4 text-severity-critical" aria-hidden />} onClick={() => setToRevoke(s)} />
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      <DataTable caption="Shared files" columns={columns} rows={list.items} rowKey={(s) => s.id} loading={list.loading}
        error={list.error} onRetry={list.reload}
        emptyTitle={box === "received" ? "Nothing has been shared with you yet" : box === "sent" ? "You haven't shared any files" : "No files have been shared"}
        emptyHint={box === "sent" ? "Open My Files and use the share button next to a file." : undefined} />
      <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      <ConfirmDialog open={toRevoke !== null} title="Withdraw access?" danger confirmLabel="Withdraw access" loading={busy !== null}
        body={<>{toRevoke?.recipient.name} will no longer be able to open “{toRevoke?.file.original_filename}”. Copies already downloaded can't be recalled.</>}
        onConfirm={revoke} onCancel={() => setToRevoke(null)} />
    </>
  );
}

export default function SharedFilesPage() {
  const { isAdmin } = useAuth();
  const [box, setBox] = useState<Box>("received");
  const tabs: { id: Box; label: string; icon: typeof Inbox }[] = [
    { id: "received", label: "Shared with me", icon: Inbox },
    { id: "sent", label: "Shared by me", icon: Send },
    ...(isAdmin ? [{ id: "all" as Box, label: "All sharing (audit)", icon: ShieldCheck }] : []),
  ];
  return (
    <>
      <PageHeader title="Shared files"
        description="Files colleagues sent you, and files you sent. Every share is checked against the data protection policy, can expire or be limited, and can be withdrawn." />
      <Panel>
        <div role="tablist" aria-label="Shared files" className="mb-4 flex flex-wrap gap-2">
          {tabs.map(({ id, label, icon: Icon }) => (
            <button key={id} type="button" role="tab" aria-selected={box === id} onClick={() => setBox(id)}
              className={cn("flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-semibold transition",
                box === id ? "bg-brand text-white shadow" : "bg-subtle text-ink-soft hover:bg-brand-light")}>
              <Icon className="h-4 w-4" aria-hidden /> {label}
            </button>
          ))}
        </div>
        <ShareList key={box} box={box} />
      </Panel>
    </>
  );
}
