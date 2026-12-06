import { useEffect, useState } from "react";
import { FlaskConical } from "lucide-react";
import { Panel } from "../ui/Panel";
import { Button } from "../ui/Button";
import { Badge } from "../ui/Badge";
import { EmptyState, ErrorState, LoadingState } from "../ui/StateViews";
import { personaApi } from "../../api/personaApi";
import { toApiError, type ApiError } from "../../api/errors";
import { useToast } from "../../context/ToastContext";
import type { ComparisonReport } from "../../types/models";
import { formatDateTime } from "../../utils/format";

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

function Plot({ modelId, name, alt }: { modelId: number; name: "supervised_comparison" | "rf_confusion_matrix" | "elbow" | "silhouette"; alt: string }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let current: string | null = null;
    personaApi.plotUrl(modelId, name).then((u) => { current = u; setUrl(u); }).catch(() => setUrl(null));
    return () => { if (current) URL.revokeObjectURL(current); };
  }, [modelId, name]);
  return url ? <img src={url} alt={alt} className="w-full rounded-xl border border-line bg-white" /> : null;
}

/**
 * Decision Tree, Random Forest, Logistic Regression and Linear Regression trained on the K-Means personas
 * (Part-I supervised objective + the NevonProjects specification's Linear Regression). The numbers
 * measure how well a supervised model reproduces the personas, not real-world accuracy.
 */
export function ModelComparison({ modelId, canRun = true }: { modelId: number; canRun?: boolean }) {
  const toast = useToast();
  const [report, setReport] = useState<ComparisonReport | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [plotKey, setPlotKey] = useState(0);

  useEffect(() => {
    setLoading(true);
    personaApi.comparison(modelId)
      .then((r) => { setReport(r); setError(null); })
      .catch((err) => { const e = toApiError(err); if (e.status === 404) setReport(null); else setError(e); })
      .finally(() => setLoading(false));
  }, [modelId]);

  const run = async () => {
    setRunning(true);
    try {
      setReport(await personaApi.runComparison(modelId));
      setPlotKey((k) => k + 1);
      toast.success("Comparison finished.");
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setRunning(false);
    }
  };

  const action = !canRun ? undefined : <Button size="sm" variant="secondary" icon={<FlaskConical className="h-4 w-4" aria-hidden />} loading={running} onClick={run}>
    {report ? "Run again" : "Run comparison"}</Button>;

  return (
    <Panel title="Supervised model comparison" description="Decision Tree, Random Forest, Logistic and Linear Regression trained on the K-Means personas (80/20 split + 5-fold CV)." actions={action}>
      {loading ? <LoadingState /> : error ? <ErrorState error={error} /> : !report ? (
        <EmptyState title="No comparison yet" hint={canRun ? "Run it to train the supervised models on this model's personas (takes a few seconds)." : "The platform operator hasn't run the comparison yet."} />
      ) : (
        <div className="space-y-5">
          <p className="text-sm text-ink-muted">
            {report.rows.toLocaleString()} customers ({report.train_rows} train / {report.test_rows} test) · best:{" "}
            <Badge tone="positive">{report.best_model}</Badge> · {formatDateTime(report.created_at)}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-ink-muted">
                <tr><th className="py-2 pr-3">Model</th><th className="px-2">Accuracy</th><th className="px-2">Precision</th>
                  <th className="px-2">Recall</th><th className="px-2">F1</th><th className="px-2">5-fold CV</th><th className="px-2">Train</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {report.models.map((m) => (
                  <tr key={m.name} className={m.name === report.best_model ? "font-semibold" : ""}>
                    <td className="py-2 pr-3">{m.name}</td>
                    <td className="px-2 tabular-nums">{pct(m.accuracy)}</td>
                    <td className="px-2 tabular-nums">{pct(m.precision_macro)}</td>
                    <td className="px-2 tabular-nums">{pct(m.recall_macro)}</td>
                    <td className="px-2 tabular-nums">{m.f1_macro.toFixed(3)}</td>
                    <td className="px-2 tabular-nums whitespace-nowrap">{pct(m.cv_accuracy_mean)} ± {pct(m.cv_accuracy_std)}</td>
                    <td className="px-2 tabular-nums">{m.train_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div key={plotKey} className="grid gap-4 lg:grid-cols-2">
            <Plot modelId={modelId} name="supervised_comparison" alt="Bar chart comparing model metrics" />
            <Plot modelId={modelId} name="rf_confusion_matrix" alt="Random Forest confusion matrix" />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <h4 className="mb-2 text-sm font-semibold">Feature importance (Random Forest)</h4>
              <ul className="space-y-2">
                {report.feature_importance_random_forest.map((f) => (
                  <li key={f.feature} className="text-sm">
                    <div className="flex justify-between"><span>{f.feature.replace(/_/g, " ")}</span><span className="tabular-nums">{pct(f.importance)}</span></div>
                    <div className="mt-1 h-2 rounded-full bg-subtle"><div className="h-2 rounded-full bg-blue-500" style={{ width: `${f.importance * 100}%` }} /></div>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h4 className="mb-2 text-sm font-semibold">Explainable rules (depth-4 decision tree)</h4>
              <pre className="max-h-64 overflow-auto rounded-xl bg-canvas p-3 text-[11px] leading-relaxed">{report.explainable_rules}</pre>
            </div>
          </div>
          <p className="rounded-xl bg-brand-light p-3 text-sm text-ink dark:bg-blue-500/15">{report.interpretation}</p>
        </div>
      )}
    </Panel>
  );
}
