import { useState, type FormEvent } from "react";
import { CheckCircle2, Pencil } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { Badge } from "../../components/ui/Badge";
import { Modal } from "../../components/ui/Modal";
import { ConfirmDialog } from "../../components/ui/ConfirmDialog";
import { TextAreaField, TextField } from "../../components/ui/Field";
import { EmptyState, ErrorState, FormError, LoadingState } from "../../components/ui/StateViews";
import { personaApi } from "../../api/personaApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDateTime, formatNumber, humanize } from "../../utils/format";
import { required } from "../../utils/validation";
import type { ModelVersion, PersonaLabel } from "../../types/models";
import { ModelComparison } from "../../components/domain/ModelComparison";

function LabelEditor({ label, onClose, onSaved }: { label: PersonaLabel; onClose: () => void; onSaved: (l: PersonaLabel) => void }) {
  const toast = useToast();
  const [name, setName] = useState(label.label);
  const [description, setDescription] = useState(label.description);
  const [color, setColor] = useState(label.color);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const problem = required(name, "Label");
    if (problem) { setError(problem); return; }
    if (!/^#[0-9a-fA-F]{6}$/.test(color)) { setError("Colour must be a hex value like #2B5A8C."); return; }
    setSaving(true);
    try {
      const saved = await personaApi.updateLabel(label.id, { label: name.trim(), description: description.trim(), color });
      onSaved(saved);
      toast.success("Persona label saved. New and existing predictions now show this name.");
      onClose();
    } catch (err) {
      setError(toApiError(err).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal open title={`Rename cluster #${label.cluster_id}`} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="label-form" loading={saving}>Save label</Button></>}>
      <form id="label-form" onSubmit={onSubmit} noValidate className="space-y-4">
        <FormError message={error} />
        <TextField label="Persona name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
        <TextAreaField label="Description" value={description} maxLength={300} onChange={(e) => setDescription(e.target.value)} />
        <div className="flex items-end gap-3">
          <TextField label="Colour" value={color} onChange={(e) => setColor(e.target.value)} wrapperClassName="flex-1" />
          <input type="color" aria-label="Pick colour" value={/^#[0-9a-fA-F]{6}$/.test(color) ? color : "#2B5A8C"}
            onChange={(e) => setColor(e.target.value)} className="h-12 w-14 cursor-pointer rounded-xl border border-line bg-surface p-1" />
        </div>
        <p className="text-xs text-ink-muted">Renaming changes only the label. The cluster, the model and past predictions stay the same.</p>
      </form>
    </Modal>
  );
}

function ModelCard({ model, canManage, onActivate, onEditLabel }: {
  model: ModelVersion; canManage: boolean; onActivate: () => void; onEditLabel: (l: PersonaLabel) => void;
}) {
  return (
    <Panel
      title={model.version}
      description={`${humanize(model.algorithm)} · ${model.n_clusters} clusters · ${formatNumber(model.trained_rows)} training records · ${formatDateTime(model.created_at)}`}
      actions={model.is_active
        ? <Badge tone="positive"><CheckCircle2 className="h-3.5 w-3.5" aria-hidden /> Active</Badge>
        : canManage ? <Button variant="secondary" size="sm" onClick={onActivate}>Activate</Button> : null}
    >
      <dl className="mb-5 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div><dt className="text-ink-muted">Silhouette score</dt><dd className="font-semibold tabular-nums">{model.silhouette_score?.toFixed(3) ?? "—"}</dd></div>
        <div><dt className="text-ink-muted">Davies–Bouldin</dt><dd className="font-semibold tabular-nums">{model.davies_bouldin?.toFixed(3) ?? "—"}</dd></div>
        <div><dt className="text-ink-muted">Inertia</dt><dd className="font-semibold tabular-nums">{model.inertia !== null ? formatNumber(Math.round(model.inertia)) : "—"}</dd></div>
        <div><dt className="text-ink-muted">Features</dt><dd className="font-medium">{model.feature_names.map(humanize).join(", ")}</dd></div>
      </dl>
      <p className="mb-4 text-xs text-ink-muted">
        Silhouette ranges from −1 to 1 (higher means better-separated clusters); lower Davies–Bouldin is better.
        Clustering has no ground-truth labels, so there is no accuracy figure.
      </p>
      <h3 className="mb-2 text-sm font-semibold">Persona labels</h3>
      <ul className="divide-y divide-line rounded-md border border-line">
        {model.labels.map((l) => (
          <li key={l.id} className="flex items-start gap-3 px-3 py-2.5 text-sm">
            <span className="mt-1 h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: l.color }} aria-hidden />
            <div className="min-w-0 flex-1">
              <p className="font-medium">{l.label} <span className="font-normal text-ink-muted">· cluster #{l.cluster_id}</span></p>
              {l.description && <p className="text-ink-muted">{l.description}</p>}
            </div>
            {canManage && <Button variant="ghost" size="sm" icon={<Pencil className="h-4 w-4" aria-hidden />} onClick={() => onEditLabel(l)} aria-label={`Rename ${l.label}`} />}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

export default function ModelsPage() {
  const toast = useToast();
  const { user } = useAuth();
  // The persona model is shared by every company: only the platform operator (or the admin of a
  // single-company install) can activate versions or rename personas. Company admins view it.
  const canManage = Boolean(user && !user.organization);
  const models = useAsync(() => personaApi.models(), []);
  const [activating, setActivating] = useState<ModelVersion | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<PersonaLabel | null>(null);

  const activate = async () => {
    if (!activating) return;
    setBusy(true);
    try {
      await personaApi.activateModel(activating.id);
      toast.success(`${activating.version} is now the active model.`);
      setActivating(null);
      models.reload();
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setBusy(false);
    }
  };

  const replaceLabel = (saved: PersonaLabel) =>
    models.setData((models.data ?? []).map((m) => ({ ...m, labels: m.labels.map((l) => (l.id === saved.id ? saved : l)) })));

  return (
    <>
      <PageHeader title="Persona models" description="Trained K-Means model versions. Exactly one version is active; every prediction records the version that produced it." />
      {!canManage && (
        <p className="mb-5 rounded-xl border border-line bg-subtle px-4 py-3 text-sm text-ink-soft">
          The persona model is shared by every company on this platform, so it's managed by the platform operator. You can review it here.
        </p>
      )}
      {models.error ? <Panel><ErrorState error={models.error} onRetry={models.reload} /></Panel>
        : !models.data ? <LoadingState />
        : models.data.length === 0 ? (
          <Panel><EmptyState title="No models trained yet" hint="Run python manage.py train_persona_model on the server, then return here to activate it." /></Panel>
        ) : (
          <div className="space-y-6">
            {models.data.map((m) => <ModelCard key={m.id} model={m} canManage={canManage} onActivate={() => setActivating(m)} onEditLabel={setEditing} />)}
            {models.data.filter((m) => m.is_active).map((m) => <ModelComparison key={`cmp-${m.id}`} modelId={m.id} canRun={canManage} />)}
          </div>
        )}
      <ConfirmDialog
        open={activating !== null}
        title="Activate this model?"
        body={<>New predictions will use <strong>{activating?.version}</strong>. Existing predictions keep the version that produced them.</>}
        confirmLabel="Activate model"
        loading={busy}
        onConfirm={activate}
        onCancel={() => setActivating(null)}
      />
      {editing && <LabelEditor label={editing} onClose={() => setEditing(null)} onSaved={replaceLabel} />}
    </>
  );
}
