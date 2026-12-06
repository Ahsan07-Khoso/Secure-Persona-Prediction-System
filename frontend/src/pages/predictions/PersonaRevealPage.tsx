import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { EyeOff, KeyRound, Lock } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { TextField } from "../../components/ui/Field";
import { EmptyState, FormError } from "../../components/ui/StateViews";
import { CertaintyMeter } from "../../components/domain/CertaintyMeter";
import { RecommendationFileActions } from "../../components/predictions/RecommendationFileActions";
import { personaApi } from "../../api/personaApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { useAuth } from "../../context/AuthContext";
import { formatDateTime } from "../../utils/format";
import type { PersonaReveal } from "../../types/models";

/**
 * Protected persona view (NevonProjects: "the user enters the detected cluster number and password to
 * see the persona"). Re-entering the password is step-up authentication: someone at an unlocked
 * screen can't read the persona, wrong passwords count towards the account lockout, and every view
 * is recorded in the audit trail.
 */
export default function PersonaRevealPage() {
  const { user } = useAuth();
  const latest = useAsync(() => personaApi.mine(), []);
  const [cluster, setCluster] = useState("");
  const [secret, setSecret] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PersonaReveal | null>(null);
  const usesCode = user ? !user.has_password : false;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const id = Number(cluster);
    if (cluster.trim() === "" || !Number.isInteger(id) || id < 0) { setError("Enter the cluster number from your prediction."); return; }
    if (!secret) { setError(usesCode ? "Enter the code from your authenticator app." : "Enter your password."); return; }
    setBusy(true);
    setError(null);
    try {
      setResult(await personaApi.reveal(id, usesCode ? { code: secret.trim() } : { password: secret }));
    } catch (err) {
      const apiError = toApiError(err);
      setError(apiError.code === "STEP_UP_FAILED" && !usesCode
        ? "That password is incorrect. Repeated wrong passwords lock your account." : apiError.message);
    } finally {
      setSecret("");
      setBusy(false);
    }
  };

  const hide = () => setResult(null);

  return (
    <>
      <PageHeader title="My persona"
        description="Personas are protected data. Enter the cluster number from your prediction and confirm your password to view it." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,4fr)_minmax(0,7fr)]">
        <Panel title="Unlock persona" description="Every view is recorded in your activity log.">
          <form onSubmit={onSubmit} noValidate className="space-y-4">
            <FormError message={error} />
            <TextField label="Cluster number" type="number" inputMode="numeric" min={0} value={cluster}
              onChange={(e) => setCluster(e.target.value)}
              hint={latest.data ? `Your latest prediction was cluster #${latest.data.cluster_id}.` : "Shown on your prediction result."} />
            <TextField label={usesCode ? "Authenticator code" : "Password"} type={usesCode ? "text" : "password"}
              autoComplete={usesCode ? "one-time-code" : "current-password"} value={secret} onChange={(e) => setSecret(e.target.value)}
              hint={usesCode ? "Your account signs in with Google/Facebook/GitHub, so confirm with your 2FA code." : undefined} />
            <Button type="submit" loading={busy} icon={<KeyRound className="h-4 w-4" aria-hidden />}>View persona</Button>
          </form>
          {latest.data === null && (
            <p className="mt-4 text-sm text-ink-muted">You haven't made a prediction yet. <Link to="/predict" className="font-medium text-brand hover:underline">Predict your persona</Link> first.</p>
          )}
        </Panel>

        {result ? (
          <Panel title={result.persona.label} description={`Cluster #${result.persona.cluster_id} · model ${result.model_version}`}
            actions={<Button size="sm" variant="ghost" icon={<EyeOff className="h-4 w-4" aria-hidden />} onClick={hide}>Hide</Button>}>
            <div className="space-y-5">
              <div className="flex items-start gap-3">
                <span className="mt-1.5 h-4 w-4 shrink-0 rounded-full" style={{ backgroundColor: result.persona.color }} aria-hidden />
                <p className="text-ink-soft">{result.persona.description || "No description has been written for this persona."}</p>
              </div>
              {result.latest_prediction ? (
                <div className="rounded-xl bg-canvas p-4">
                  <p className="mb-2 text-sm text-ink-muted">Your latest prediction in this cluster ({formatDateTime(result.latest_prediction.created_at)}) ·
                    {" "}{result.your_predictions_in_cluster} in total</p>
                  <CertaintyMeter value={result.latest_prediction.confidence} />
                </div>
              ) : <p className="text-sm text-ink-muted">You have no predictions in this cluster.</p>}
              <div>
                <h3 className="text-sm font-semibold">Recommendations ({result.recommendations.length})</h3>
                <ul className="mt-2 space-y-2">
                  {result.recommendations.map((r) => (
                    <li key={r.id} className="rounded-md border border-line p-3 text-sm">
                      <p className="font-medium">{r.title}</p>
                      <p className="mt-0.5 text-ink-muted">{r.body}</p>
                    </li>
                  ))}
                </ul>
              </div>
              {result.latest_prediction && <RecommendationFileActions predictionId={result.latest_prediction.id} />}
            </div>
          </Panel>
        ) : (
          <Panel>
            <EmptyState title="Persona locked" hint="Confirm your password to view the persona and its recommendations."
              icon={<Lock className="h-8 w-8" aria-hidden />} />
          </Panel>
        )}
      </div>
    </>
  );
}
