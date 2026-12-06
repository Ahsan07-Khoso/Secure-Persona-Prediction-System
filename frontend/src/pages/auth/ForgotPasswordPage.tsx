import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { TextField } from "../../components/ui/Field";
import { FormError } from "../../components/ui/StateViews";
import { authApi } from "../../api/authApi";
import { toApiError } from "../../api/errors";
import { EMAIL_RE } from "../../utils/validation";

/** Matches the server's per-address cooldown (accounts/views.py RESEND_COOLDOWN_SECONDS). */
const RESEND_COOLDOWN_SECONDS = 60;

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const onSubmit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!EMAIL_RE.test(email.trim())) {
      setError("Enter the email address of your account.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      // The answer is the same whether or not the address is registered (no account discovery).
      setSent(await authApi.requestPasswordReset(email.trim()));
      setCooldown(RESEND_COOLDOWN_SECONDS);
    } catch (err) {
      setError(toApiError(err).message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout title="Forgot password" subtitle="We'll email you a link to choose a new password.">
      {sent ? (
        <div className="space-y-5">
          <p role="status" className="rounded-xl bg-green-50 p-4 text-sm font-medium text-green-700 dark:bg-green-500/10 dark:text-green-300">{sent}</p>
          <p className="text-sm text-ink-muted">
            The link works once and expires in 60 minutes. Check your spam folder if it doesn't arrive.
          </p>
          <FormError message={error} />
          <Button variant="secondary" className="w-full" onClick={() => onSubmit()} loading={submitting} disabled={cooldown > 0}>
            {cooldown > 0 ? `Send again in ${cooldown}s` : "Send the link again"}
          </Button>
          <div className="flex justify-between text-sm">
            <button type="button" className="font-semibold text-brand hover:underline"
              onClick={() => { setSent(null); setError(null); }}>Use a different email</button>
            <Link to="/login" className="font-semibold text-brand hover:underline">Back to sign in</Link>
          </div>
        </div>
      ) : (
        <form onSubmit={onSubmit} noValidate className="space-y-5">
          <FormError message={error} />
          <TextField label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} autoFocus />
          <Button type="submit" size="lg" className="w-full" loading={submitting}>Send reset link</Button>
          <p className="text-center text-sm text-ink-muted">
            Remembered it? <Link to="/login" className="font-semibold text-brand hover:underline">Sign in</Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
