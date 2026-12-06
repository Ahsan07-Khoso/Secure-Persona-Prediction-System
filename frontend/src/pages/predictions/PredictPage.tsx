import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { SelectField, TextField } from "../../components/ui/Field";
import { EmptyState, ErrorState, FormError, LoadingState } from "../../components/ui/StateViews";
import { CertaintyMeter } from "../../components/domain/CertaintyMeter";
import { PersonaBadge } from "../../components/domain/StatusBadges";
import { RecommendationFileActions } from "../../components/predictions/RecommendationFileActions";
import { personaApi } from "../../api/personaApi";
import { predictionApi } from "../../api/predictionApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { useToast } from "../../context/ToastContext";
import { GENDERS } from "../../utils/constants";
import { formatDateTime, formatNumber, humanize } from "../../utils/format";
import { hasErrors, numberInRange, type FieldErrors } from "../../utils/validation";
import type { Gender, Prediction } from "../../types/models";

interface PredictForm {
  age: string;
  gender: string;
  income: string;
  spending_score: string;
  activity_frequency: string;
}

/** Ranges match the cleaned training data rules (docs/ML_DATA_SPEC.md). The API validates them again. */
export function validatePrediction(f: PredictForm): FieldErrors<PredictForm> {
  return {
    age: numberInRange(f.age, "Age", 18, 100, true),
    gender: f.gender ? undefined : "Select an option.",
    income: numberInRange(f.income, "Annual income", 1, 10_000_000),
    spending_score: numberInRange(f.spending_score, "Spending score", 1, 100),
    activity_frequency: numberInRange(f.activity_frequency, "Purchase count", 0, 1000, true),
  };
}

export default function PredictPage() {
  const toast = useToast();
  const model = useAsync(() => personaApi.active(), []);
  const [form, setForm] = useState<PredictForm>({ age: "", gender: "", income: "", spending_score: "", activity_frequency: "" });
  const [errors, setErrors] = useState<FieldErrors<PredictForm>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<Prediction | null>(null);

  const field = (name: keyof PredictForm) => ({
    value: form[name],
    error: errors[name],
    onChange: (e: { target: { value: string } }) => {
      setForm((f) => ({ ...f, [name]: e.target.value }));
      setErrors((er) => ({ ...er, [name]: undefined }));
    },
  });

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const next = validatePrediction(form);
    setErrors(next);
    if (hasErrors(next)) return;
    setSubmitting(true);
    setFormError(null);
    try {
      const prediction = await predictionApi.create({
        age: Number(form.age),
        gender: form.gender as Gender,
        income: Number(form.income),
        spending_score: Number(form.spending_score),
        activity_frequency: Number(form.activity_frequency),
      });
      setResult(prediction);
      toast.success(`Predicted persona: ${prediction.persona.label}`);
    } catch (err) {
      const apiError = toApiError(err);
      setErrors(apiError.fieldErrors as FieldErrors<PredictForm>);
      setFormError(apiError.code === "MODEL_UNAVAILABLE"
        ? "No trained model is active yet. An administrator needs to train and activate one."
        : apiError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Predict persona"
        description="Enter a customer's profile. The active K-Means model assigns the nearest persona."
      />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Panel title="Customer profile">
          <form onSubmit={onSubmit} noValidate className="space-y-4">
            <FormError message={formError} />
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label="Age" type="number" inputMode="numeric" min={18} max={100} hint="18–100 years" {...field("age")} />
              <SelectField label="Gender" hint="Stored with the prediction; not used by the model" {...field("gender")}>
                <option value="">Select…</option>
                {GENDERS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
              </SelectField>
            </div>
            <TextField label="Annual household income" type="number" inputMode="decimal" min={1}
              hint="Same currency units as the training data" {...field("income")} />
            <TextField label="Spending score" type="number" inputMode="decimal" min={1} max={100}
              hint="1–100: where this customer's total spending ranks among all customers" {...field("spending_score")} />
            <TextField label="Activity frequency" type="number" inputMode="numeric" min={0}
              hint="Number of purchases across web, catalogue and store" {...field("activity_frequency")} />
            <Button type="submit" loading={submitting} className="w-full sm:w-auto">Predict persona</Button>
          </form>
        </Panel>

        <div className="space-y-6">
          {result ? (
            <Panel title="Result" description={`Model ${result.model_version} · ${formatDateTime(result.created_at)}`}>
              <div className="space-y-5">
                <div>
                  <p className="text-sm text-ink-muted">Predicted persona</p>
                  <p className="mt-1 flex items-center gap-3 text-2xl font-semibold">
                    <span className="h-4 w-4 rounded-full" style={{ backgroundColor: result.persona.color }} aria-hidden />
                    {result.persona.label}
                  </p>
                </div>
                <CertaintyMeter value={result.confidence} />
                <dl className="grid grid-cols-2 gap-x-6 gap-y-2 rounded-md bg-canvas p-4 text-sm sm:grid-cols-3">
                  <div><dt className="text-ink-muted">Age</dt><dd className="font-medium">{result.input.age}</dd></div>
                  <div><dt className="text-ink-muted">Gender</dt><dd className="font-medium">{humanize(result.input.gender)}</dd></div>
                  <div><dt className="text-ink-muted">Income</dt><dd className="font-medium">{formatNumber(result.input.income)}</dd></div>
                  <div><dt className="text-ink-muted">Spending score</dt><dd className="font-medium">{result.input.spending_score}</dd></div>
                  <div><dt className="text-ink-muted">Activity frequency</dt><dd className="font-medium">{result.input.activity_frequency}</dd></div>
                  <div><dt className="text-ink-muted">Cluster</dt><dd className="font-medium">#{result.cluster_id}</dd></div>
                </dl>
                {result.recommendations && result.recommendations.length > 0 && (
                  <div>
                    <h3 className="text-sm font-semibold">Recommendations for this persona</h3>
                    <ul className="mt-2 space-y-2">
                      {result.recommendations.map((r) => (
                        <li key={r.id} className="rounded-md border border-line p-3 text-sm">
                          <p className="font-medium">{r.title}</p>
                          <p className="mt-0.5 text-ink-muted">{r.body}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <RecommendationFileActions predictionId={result.id} />
                <p className="text-sm text-ink-muted">Your cluster number is <strong>#{result.cluster_id}</strong>. Open{" "}
                  <Link to="/persona" className="font-medium text-brand hover:underline">My Persona</Link> and confirm your password to view the full persona later.</p>
                <Link to="/predictions" className="inline-block text-sm font-medium text-brand hover:underline">See prediction history</Link>
              </div>
            </Panel>
          ) : (
            <Panel><EmptyState title="No prediction yet" hint="Fill in the profile and select Predict persona." /></Panel>
          )}

          <Panel title="Personas in the active model">
            {model.error ? (
              model.error.code === "MODEL_UNAVAILABLE"
                ? <EmptyState title="No active model" hint="An administrator needs to train and activate a model first." />
                : <ErrorState error={model.error} onRetry={model.reload} />
            ) : !model.data ? <LoadingState /> : (
              <>
                <ul className="space-y-3">
                  {model.data.labels.map((l) => (
                    <li key={l.id} className="text-sm">
                      <PersonaBadge persona={l} />
                      {l.description && <p className="ml-4 mt-0.5 text-ink-muted">{l.description}</p>}
                    </li>
                  ))}
                </ul>
                <p className="mt-4 flex items-start gap-2 text-xs text-ink-muted">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                  Model {model.data.model_version}, trained on {model.data.feature_names.map(humanize).join(", ").toLowerCase()}.
                </p>
              </>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}
