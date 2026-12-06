import { useState, type FormEvent } from "react";
import { Pencil } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { Modal } from "../../components/ui/Modal";
import { Badge } from "../../components/ui/Badge";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { SelectField, TextField } from "../../components/ui/Field";
import { FormError } from "../../components/ui/StateViews";
import { SeverityBadge } from "../../components/domain/StatusBadges";
import { securityApi } from "../../api/securityApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { useToast } from "../../context/ToastContext";
import { SEVERITIES } from "../../utils/constants";
import { formatDateTime, humanize } from "../../utils/format";
import { hasErrors, numberInRange, type FieldErrors } from "../../utils/validation";
import type { DetectionRule, Severity } from "../../types/models";

interface RuleForm { threshold: string; window_minutes: string; cooldown_minutes: string; severity: Severity; is_enabled: boolean }

function RuleEditor({ rule, onClose, onSaved }: { rule: DetectionRule; onClose: () => void; onSaved: (r: DetectionRule) => void }) {
  const toast = useToast();
  const [form, setForm] = useState<RuleForm>({
    threshold: String(rule.threshold), window_minutes: String(rule.window_minutes),
    cooldown_minutes: String(rule.cooldown_minutes), severity: rule.severity, is_enabled: rule.is_enabled,
  });
  const [errors, setErrors] = useState<FieldErrors<RuleForm>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const next: FieldErrors<RuleForm> = {
      threshold: numberInRange(form.threshold, "Threshold", 1, 10000, true),
      window_minutes: numberInRange(form.window_minutes, "Window", 1, 10080, true),
      cooldown_minutes: numberInRange(form.cooldown_minutes, "Cooldown", 0, 10080, true),
    };
    setErrors(next);
    if (hasErrors(next)) return;
    setSaving(true);
    setFormError(null);
    try {
      const saved = await securityApi.updateRule(rule.id, {
        threshold: Number(form.threshold), window_minutes: Number(form.window_minutes),
        cooldown_minutes: Number(form.cooldown_minutes), severity: form.severity, is_enabled: form.is_enabled,
      });
      onSaved(saved);
      toast.success(`${saved.name} updated.`);
      onClose();
    } catch (err) {
      const apiError = toApiError(err);
      setErrors(apiError.fieldErrors as FieldErrors<RuleForm>);
      setFormError(apiError.message);
    } finally {
      setSaving(false);
    }
  };

  const set = (name: "threshold" | "window_minutes" | "cooldown_minutes") => ({
    value: form[name], error: errors[name],
    onChange: (e: { target: { value: string } }) => { setForm((f) => ({ ...f, [name]: e.target.value })); setErrors((er) => ({ ...er, [name]: undefined })); },
  });

  return (
    <Modal open title={`Edit rule: ${rule.name}`} onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="rule-form" loading={saving}>Save rule</Button></>}>
      <form id="rule-form" onSubmit={onSubmit} noValidate className="space-y-4">
        <p className="text-sm text-ink-muted">{rule.description}</p>
        <FormError message={formError} />
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField label="Threshold" type="number" min={1} hint="Events needed to trigger" {...set("threshold")} />
          <TextField label="Window (min)" type="number" min={1} hint="Counting period" {...set("window_minutes")} />
          <TextField label="Cooldown (min)" type="number" min={0} hint="Minimum gap between alerts" {...set("cooldown_minutes")} />
        </div>
        <SelectField label="Severity" value={form.severity} onChange={(e) => setForm((f) => ({ ...f, severity: e.target.value as Severity }))}>
          {SEVERITIES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </SelectField>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_enabled} onChange={(e) => setForm((f) => ({ ...f, is_enabled: e.target.checked }))}
            className="h-4 w-4 rounded border-line text-brand focus:ring-brand/30" />
          Rule enabled
        </label>
        {!form.is_enabled && <p className="text-xs text-severity-high">While disabled, this behaviour won't be detected or alerted.</p>}
      </form>
    </Modal>
  );
}

export default function DetectionRulesPage() {
  const rules = useAsync(() => securityApi.rules(), []);
  const [editing, setEditing] = useState<DetectionRule | null>(null);

  const columns: Column<DetectionRule>[] = [
    {
      key: "name", header: "Rule",
      render: (r) => (
        <div className="min-w-[14rem]">
          <p className="font-medium">{r.name}{" "}
            {r.scope === "ORGANIZATION" && <Badge tone="brand">Customised for your company</Badge>}</p>
          <p className="text-xs text-ink-muted">{r.description}</p>
        </div>
      ),
    },
    { key: "threshold", header: "Threshold", className: "tabular-nums", render: (r) => r.threshold },
    { key: "window", header: "Window", className: "whitespace-nowrap", render: (r) => `${r.window_minutes} min` },
    { key: "cooldown", header: "Cooldown", hideBelow: "lg", className: "whitespace-nowrap", render: (r) => `${r.cooldown_minutes} min` },
    { key: "severity", header: "Severity", render: (r) => <SeverityBadge severity={r.severity} /> },
    { key: "enabled", header: "State", render: (r) => <Badge tone={r.is_enabled ? "positive" : "neutral"}>{r.is_enabled ? "Enabled" : "Disabled"}</Badge> },
    { key: "updated", header: "Last changed", hideBelow: "xl", render: (r) => <span className="whitespace-nowrap text-ink-muted">{formatDateTime(r.updated_at)}</span> },
    {
      key: "edit", header: "", className: "text-right",
      render: (r) => <Button variant="ghost" size="sm" icon={<Pencil className="h-4 w-4" aria-hidden />} onClick={() => setEditing(r)}>Edit</Button>,
    },
  ];

  return (
    <>
      <PageHeader title="Detection rules" description="Thresholds used by the leakage-prevention engine. Your changes apply only to your company (the platform defaults and other companies are unaffected) from the next request." />
      <Panel>
        <DataTable caption="Detection rules" columns={columns} rows={rules.data ?? []} rowKey={(r) => r.id} loading={rules.loading}
          error={rules.error} onRetry={rules.reload} emptyTitle="No rules configured" emptyHint="Default rules are created by the database migrations." />
      </Panel>
      {editing && (
        <RuleEditor rule={editing} onClose={() => setEditing(null)}
          onSaved={(saved) => rules.setData((rules.data ?? []).map((r) => (r.id === saved.id ? saved : r)))} />
      )}
    </>
  );
}
