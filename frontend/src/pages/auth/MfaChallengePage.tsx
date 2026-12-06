import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { TextField } from "../../components/ui/Field";
import { FormError } from "../../components/ui/StateViews";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { toApiError } from "../../api/errors";

/** Second sign-in step: a 6-digit authenticator code or a one-time recovery code. */
export default function MfaChallengePage() {
  const { verifyMfa } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [params] = useSearchParams();
  const state = (location.state ?? {}) as { ticket?: string; next?: string };
  // Password sign-in passes the ticket in navigation state; social sign-in passes it in the URL.
  const ticket = state.ticket ?? params.get("ticket") ?? "";
  const next = state.next ?? params.get("next") ?? "/dashboard";

  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (!ticket) {
    return (
      <AuthLayout title="Two-factor sign-in" subtitle="Your sign-in attempt has expired.">
        <Link to="/login" className="font-semibold text-brand hover:underline">Start signing in again</Link>
      </AuthLayout>
    );
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!code.trim()) {
      setError("Enter the code from your authenticator app.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const me = await verifyMfa!(ticket, code.trim());
      toast.success(me.role === "ADMIN" ? "Admin login successful" : "Login successful");
      navigate(next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard", { replace: true });
    } catch (err) {
      const apiError = toApiError(err);
      if (apiError.code === "TOKEN_INVALID") {
        setError("Your sign-in attempt expired. Start again.");
      } else {
        setError(apiError.code === "MFA_INVALID"
          ? "That code isn't valid. Check your phone's clock is set automatically, or use a recovery code."
          : apiError.message);
      }
      setCode("");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout title="Two-factor sign-in" subtitle="Enter the 6-digit code from your authenticator app.">
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        <div className="flex items-center gap-3 rounded-xl bg-brand-light px-3.5 py-3 text-sm text-brand dark:bg-blue-500/15">
          <ShieldCheck className="h-5 w-5 shrink-0" aria-hidden />
          Your account is protected with two-factor authentication.
        </div>
        <FormError message={error} />
        <TextField
          label="Verification code"
          inputMode="numeric"
          autoComplete="one-time-code"
          placeholder="123 456"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          hint="Lost your phone? Enter one of your recovery codes instead (e.g. abcd-2345)."
          autoFocus
        />
        <Button type="submit" size="lg" className="w-full" loading={submitting}>Verify and sign in</Button>
        <p className="text-center text-sm text-ink-muted">
          <Link to="/login" className="font-semibold text-brand hover:underline">Back to sign in</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
