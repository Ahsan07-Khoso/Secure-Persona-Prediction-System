import { useState, type FormEvent } from "react";
import { Download, Lock, Pencil, Share2, Trash2, Upload } from "lucide-react";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { Button } from "../components/ui/Button";
import { Modal } from "../components/ui/Modal";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { DataTable, type Column } from "../components/ui/DataTable";
import { Pagination } from "../components/ui/Pagination";
import { FilterBar, SearchInput } from "../components/ui/FilterBar";
import { FilterSelect, SelectField, TextAreaField, TextField } from "../components/ui/Field";
import { Badge } from "../components/ui/Badge";
import { FormError } from "../components/ui/StateViews";
import { FileDropzone, validateUpload } from "../components/domain/FileDropzone";
import { FileStatusBadge, SensitivityBadge } from "../components/domain/StatusBadges";
import { UserCell } from "../components/domain/UserCell";
import { ShareDialog } from "../components/files/ShareDialog";
import { fileApi } from "../api/fileApi";
import { toApiError } from "../api/errors";
import { usePaginatedList } from "../hooks/usePaginatedList";
import { useToast } from "../context/ToastContext";
import { useAuth } from "../context/AuthContext";
import { PAGE_SIZE, SENSITIVITIES, SENSITIVITY_HELP } from "../utils/constants";
import { formatBytes, formatDateTime, humanize } from "../utils/format";
import type { ProtectedFile, Sensitivity } from "../types/models";

function UploadDialog({ open, onClose, onUploaded }: { open: boolean; onClose: () => void; onUploaded: () => void }) {
  const toast = useToast();
  const [file, setFile] = useState<File | null>(null);
  const [sensitivity, setSensitivity] = useState<Sensitivity>("INTERNAL");
  const [description, setDescription] = useState("");
  const [department, setDepartment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);

  const reset = () => { setFile(null); setDescription(""); setDepartment(""); setSensitivity("INTERNAL"); setError(null); setProgress(null); };
  const close = () => { if (progress === null) { reset(); onClose(); } };

  const select = (f: File | null) => { setFile(f); setError(f ? validateUpload(f) : null); };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) { setError("Choose a file to upload."); return; }
    const problem = validateUpload(file);
    if (problem) { setError(problem); return; }
    setProgress(0);
    try {
      await fileApi.upload(file, sensitivity, description.trim(), setProgress, department.trim());
      toast.success(`${file.name} uploaded.`);
      reset();
      onUploaded();
      onClose();
    } catch (err) {
      setError(toApiError(err).message);
      setProgress(null);
    }
  };

  return (
    <Modal open={open} title="Upload a protected file" onClose={close}
      footer={<>
        <Button variant="secondary" onClick={close} disabled={progress !== null}>Cancel</Button>
        <Button type="submit" form="upload-form" loading={progress !== null}>{progress !== null ? `Uploading ${progress}%` : "Upload file"}</Button>
      </>}
    >
      <form id="upload-form" onSubmit={onSubmit} noValidate className="space-y-4">
        <FormError message={error} />
        <FileDropzone file={file} onSelect={select} disabled={progress !== null} />
        <SelectField label="Sensitivity" value={sensitivity} onChange={(e) => setSensitivity(e.target.value as Sensitivity)} hint={SENSITIVITY_HELP[sensitivity]}>
          {SENSITIVITIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </SelectField>
        <TextField label="Department" maxLength={60} value={department} onChange={(e) => setDepartment(e.target.value)}
          hint="Optional. Restricts the file to people in this department (for example Finance). Leave empty for everyone with enough clearance." />
        <TextAreaField label="Description" hint="Optional" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
        <p className="flex items-center gap-1.5 text-xs text-ink-muted"><Lock className="h-3.5 w-3.5" aria-hidden /> Stored encrypted with AES-256-GCM.</p>
      </form>
    </Modal>
  );
}

const RANK: Record<Sensitivity, number> = { PUBLIC: 0, INTERNAL: 1, CONFIDENTIAL: 2, HIGHLY_CONFIDENTIAL: 3 };

function EditDialog({ file, isAdmin, onClose, onSaved }: { file: ProtectedFile; isAdmin: boolean; onClose: () => void; onSaved: (f: ProtectedFile) => void }) {
  const toast = useToast();
  const [sensitivity, setSensitivity] = useState<Sensitivity>(file.sensitivity);
  const [description, setDescription] = useState(file.description);
  const [department, setDepartment] = useState(file.department ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // Declassifying a confidential file widens who can read it, so only admins may do it (server-enforced).
  const lockedLevels = !isAdmin && RANK[file.sensitivity] >= RANK.CONFIDENTIAL;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const saved = await fileApi.update(file.id, { sensitivity, description: description.trim(), department: department.trim() });
      onSaved(saved);
      toast.success("File updated.");
      onClose();
    } catch (err) {
      setError(toApiError(err).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal open title={`Edit ${file.original_filename}`} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="edit-file-form" loading={saving}>Save changes</Button></>}>
      <form id="edit-file-form" onSubmit={onSubmit} noValidate className="space-y-4">
        <FormError message={error} />
        <SelectField label="Sensitivity" value={sensitivity} onChange={(e) => setSensitivity(e.target.value as Sensitivity)}
          hint={lockedLevels ? "Only administrators can lower the sensitivity of a confidential file." : SENSITIVITY_HELP[sensitivity]}>
          {SENSITIVITIES.map((s) => (
            <option key={s} value={s} disabled={lockedLevels && RANK[s] < RANK[file.sensitivity]}>{humanize(s)}</option>
          ))}
        </SelectField>
        <TextField label="Department" maxLength={60} value={department} onChange={(e) => setDepartment(e.target.value)}
          hint="Empty means any department." />
        <TextAreaField label="Description" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
      </form>
    </Modal>
  );
}

export default function FilesPage() {
  const toast = useToast();
  const { isAdmin } = useAuth();
  const [editing, setEditing] = useState<ProtectedFile | null>(null);
  const list = usePaginatedList(fileApi.list, { search: "", sensitivity: "", ordering: "-uploaded_at" });
  const [uploadOpen, setUploadOpen] = useState(false);
  const [downloading, setDownloading] = useState<number | null>(null);
  const [toDelete, setToDelete] = useState<ProtectedFile | null>(null);
  const [sharing, setSharing] = useState<ProtectedFile | null>(null);
  const [deleting, setDeleting] = useState(false);

  const download = async (f: ProtectedFile) => {
    setDownloading(f.id);
    try {
      await fileApi.download(f);
    } catch (err) {
      const e = toApiError(err);
      toast.error(e.message); // the server explains: denied (and recorded), quarantined, or downloads paused
      if (e.status === 403 || e.status === 404) list.reload();
    } finally {
      setDownloading(null);
    }
  };

  const confirmDelete = async () => {
    if (!toDelete) return;
    setDeleting(true);
    try {
      await fileApi.remove(toDelete.id);
      toast.success(`${toDelete.original_filename} deleted.`);
      setToDelete(null);
      list.reload();
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setDeleting(false);
    }
  };

  const columns: Column<ProtectedFile>[] = [
    {
      key: "name", header: "File name",
      render: (f) => (
        <div className="min-w-[12rem]">
          <p className="break-all font-semibold text-ink-strong">
            {f.original_filename}
            {f.security_status === "QUARANTINED" && <span className="ml-2 align-middle"><FileStatusBadge status="QUARANTINED" /></span>}
          </p>
          {f.description && <p className="line-clamp-1 text-xs text-ink-muted">{f.description}</p>}
          <div className="mt-1 flex flex-wrap gap-1">
            {f.encrypted && <Badge tone="positive"><Lock className="h-3 w-3" aria-hidden /> Encrypted</Badge>}
            {f.department && <Badge tone="neutral">{f.department} only</Badge>}
          </div>
        </div>
      ),
    },
    { key: "size", header: "Size", className: "whitespace-nowrap tabular-nums", render: (f) => formatBytes(f.size_bytes) },
    { key: "type", header: "Type", hideBelow: "xl", render: (f) => <span className="text-ink-muted">{f.extension.replace(".", "").toUpperCase()}</span> },
    { key: "owner", header: "Owner", hideBelow: "md", render: (f) => <UserCell user={f.owner} /> },
    { key: "sensitivity", header: "Sensitivity", render: (f) => <SensitivityBadge level={f.sensitivity} /> },
    { key: "uploaded", header: "Uploaded", hideBelow: "lg", render: (f) => <span className="whitespace-nowrap">{formatDateTime(f.uploaded_at)}</span> },
    { key: "status", header: "Security", hideBelow: "lg", render: (f) => <FileStatusBadge status={f.security_status} /> },
    {
      key: "actions", header: "Actions", className: "text-right",
      render: (f) => (
        <div className="flex justify-end gap-1">
          {f.can_download && (
            <Button variant="ghost" size="sm" aria-label={`Download ${f.original_filename}`} loading={downloading === f.id}
              icon={<Download className="h-4 w-4" aria-hidden />} onClick={() => download(f)} />
          )}
          {f.can_edit && f.security_status !== "QUARANTINED" && (f.sensitivity !== "HIGHLY_CONFIDENTIAL" || isAdmin) && (
            <Button variant="ghost" size="sm" aria-label={`Share ${f.original_filename}`}
              icon={<Share2 className="h-4 w-4" aria-hidden />} onClick={() => setSharing(f)} />
          )}
          {f.can_edit && (
            <Button variant="ghost" size="sm" aria-label={`Edit ${f.original_filename}`}
              icon={<Pencil className="h-4 w-4" aria-hidden />} onClick={() => setEditing(f)} />
          )}
          {f.can_delete && (
            <Button variant="ghost" size="sm" aria-label={`Delete ${f.original_filename}`}
              icon={<Trash2 className="h-4 w-4 text-severity-critical" aria-hidden />} onClick={() => setToDelete(f)} />
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Protected files"
        description="Files are encrypted with AES-256, checked on upload, and every download is authorised by role, clearance and department, and logged."
        actions={<Button icon={<Upload className="h-4 w-4" aria-hidden />} onClick={() => setUploadOpen(true)}>Upload file</Button>}
      />
      <Panel>
        <FilterBar onReset={list.resetFilters}>
          <SearchInput value={String(list.filters.search)} onChange={(v) => list.setFilter("search", v)} placeholder="File name or owner" />
          <FilterSelect label="Sensitivity" value={String(list.filters.sensitivity)} onChange={(e) => list.setFilter("sensitivity", e.target.value)}>
            <option value="">Any sensitivity</option>
            {SENSITIVITIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </FilterSelect>
        </FilterBar>
        <DataTable
          caption="Protected files"
          columns={columns}
          rows={list.items}
          rowKey={(f) => f.id}
          loading={list.loading}
          error={list.error}
          onRetry={list.reload}
          emptyTitle="No files yet"
          emptyHint="Upload a file and choose its sensitivity level to control who can open it."
        />
        <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      </Panel>
      <UploadDialog open={uploadOpen} onClose={() => setUploadOpen(false)} onUploaded={list.reload} />
      {editing && (
        <EditDialog file={editing} isAdmin={isAdmin} onClose={() => setEditing(null)}
          onSaved={(saved) => list.replaceItem((x) => x.id === saved.id, saved)} />
      )}
      {sharing && <ShareDialog file={sharing} onClose={() => setSharing(null)} />}
      <ConfirmDialog
        open={toDelete !== null}
        title="Delete this file?"
        body={<>“{toDelete?.original_filename}” will be removed for everyone. The deletion is recorded in the activity log.</>}
        confirmLabel="Delete file"
        danger
        loading={deleting}
        onConfirm={confirmDelete}
        onCancel={() => setToDelete(null)}
      />
    </>
  );
}
