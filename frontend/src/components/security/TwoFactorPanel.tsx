import { useState, type FormEvent } from "react";
import { Copy, KeyRound, ShieldCheck, ShieldOff } from "lucide-react";
import { Panel } from "../ui/Panel";
import { Button } from "../ui/Button";
import { TextField } from "../ui/Field";
import { FormError } from "../ui/StateViews";
import { Badge } from "../ui/Badge";
import { authApi } from "../../api/authApi";
import { toApiError } from "../../api/errors";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import type { MfaSetup, User } from "../../types/models";

type Step = "idle" | "scan" | "codes" | "disable";

/**
 * Two-factor authentication (TOTP): scan a QR code with an authenticator app, confirm a code,
 * then save the one-time recovery codes (shown only once).
 */
export function TwoFactorPanel({ user }: { user: User }) {
  const { setUser } = useAuth();
  const toast = useToast();
  const [step, setStep] = useState<Step>("idle");
  const [setup, setSetup] = useState<MfaSetup | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      const e = toApiError(err);
      setError(e.code === "MFA_INVALID" ? "That code isn't valid. Enter the current 6-digit code." : e.fieldErrors.password ?? e.message);
    } finally {
      setBusy(false);
    }
  };

  const start = () => run(async () => {
    setSetup(await authApi.mfaSetup());
    setCode("");
    setStep("scan");
  });

  const confirm = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const res = await authApi.mfaEnable(code.trim());
      setCodes(res.recovery_codes);
      setStep("codes");
      setUser({ ...user, mfa_enabled: true });
      toast.success("Two-factor authentication is on.");
    });
  };

  const disable = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      setUser(await authApi.mfaDisable({ password, code: code.trim() }));
      setStep("idle");
      setPassword("");
      setCode("");
      toast.success("Two-factor authentication is off.");
    });
  };

  const copyCodes = async () => {
    try {
      await navigator.clipboard.writeText(codes.join("\n"));
      toast.success("Recovery codes copied.");
    } catch {
      toast.error("Couldn't copy; select the codes and copy them manually.");
    }
  };

  return (
    <Panel
      title="Two-factor authentication"
      description="Require a code from your phone in addition to your password."
      actions={user.mfa_enabled ? <Badge tone="positive"><ShieldCheck className="h-3.5 w-3.5" aria-hidden /> On</Badge>
                                : <Badge tone="medium"><ShieldOff className="h-3.5 w-3.5" aria-hidden /> Off</Badge>}
    >
      <FormError message={error} />

      {step === "idle" && !user.mfa_enabled && (
        <div className="space-y-3 text-sm text-ink-soft">
          <p>Use Google Authenticator, Microsoft Authenticator or Authy. Even if someone learns your password, they can't sign in without your phone.</p>
          <Button icon={<KeyRound className="h-4 w-4" aria-hidden />} onClick={start} loading={busy}>Set up two-factor</Button>
        </div>
      )}

      {step === "scan" && setup && (
        <form onSubmit={confirm} className="space-y-4">
          <ol className="list-decimal space-y-1 pl-5 text-sm text-ink-soft">
            <li>Open your authenticator app and add an account.</li>
            <li>Scan the QR code, or enter the key manually.</li>
            <li>Type the 6-digit code the app shows.</li>
          </ol>
          <div className="flex flex-col items-center gap-4 sm:flex-row sm:items-start">
            {setup.qr_svg ? (
              <img src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr_svg)}`} alt="QR code for your authenticator app"
                   className="h-44 w-44 rounded-xl border border-line bg-white p-2" />
            ) : (
              <p className="text-sm text-ink-muted">QR code unavailable; use the key.</p>
            )}
            <div className="min-w-0 flex-1 space-y-2 text-sm">
              <p className="text-ink-muted">Setup key</p>
              <code className="block break-all rounded-lg bg-canvas px-3 py-2 font-mono text-[13px] tracking-wider">
                {setup.secret.replace(/(.{4})/g, "$1 ").trim()}
              </code>
              <TextField label="6-digit code" inputMode="numeric" autoComplete="one-time-code" value={code}
                         onChange={(e) => setCode(e.target.value)} placeholder="123456" />
              <div className="flex gap-2">
                <Button type="submit" loading={busy} disabled={code.replace(/\s/g, "").length < 6}>Turn on</Button>
                <Button variant="ghost" onClick={() => setStep("idle")}>Cancel</Button>
              </div>
            </div>
          </div>
        </form>
      )}

      {step === "codes" && (
        <div className="space-y-3">
          <p className="text-sm text-ink-soft">
            Save these <strong>recovery codes</strong> somewhere safe. Each works once if you lose your phone.
            They won't be shown again.
          </p>
          <ul className="grid grid-cols-2 gap-2 rounded-xl bg-canvas p-3 font-mono text-sm">
            {codes.map((c) => <li key={c}>{c}</li>)}
          </ul>
          <div className="flex gap-2">
            <Button variant="secondary" icon={<Copy className="h-4 w-4" aria-hidden />} onClick={copyCodes}>Copy codes</Button>
            <Button onClick={() => { setCodes([]); setStep("idle"); }}>I've saved them</Button>
          </div>
        </div>
      )}

      {user.mfa_enabled && step === "idle" && (
        <div className="space-y-3 text-sm text-ink-soft">
          <p>Two-factor authentication is protecting your account.</p>
          <Button variant="secondary" onClick={() => { setStep("disable"); setCode(""); }}>Turn off</Button>
        </div>
      )}

      {step === "disable" && (
        <form onSubmit={disable} className="max-w-sm space-y-3">
          {user.has_password && (
            <TextField label="Password" type="password" autoComplete="current-password" value={password}
                       onChange={(e) => setPassword(e.target.value)} />
          )}
          <TextField label="Authenticator or recovery code" value={code} onChange={(e) => setCode(e.target.value)} />
          <div className="flex gap-2">
            <Button type="submit" variant="danger" loading={busy}>Turn off two-factor</Button>
            <Button variant="ghost" onClick={() => setStep("idle")}>Cancel</Button>
          </div>
        </form>
      )}
    </Panel>
  );
}
