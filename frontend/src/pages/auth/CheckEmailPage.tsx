import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { MailOpen } from "lucide-react";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { authApi } from "../../api/authApi";
import { toApiError } from "../../api/errors";

const RESEND_COOLDOWN_SECONDS = 60;

/** Shown right after sign-up: the account exists but must be verified from the inbox. */
export default function CheckEmailPage() {
  const location = useLocation();
  const email = ((location.state ?? {}) as { email?: string }).email ?? "";
  const [cooldown, setCooldown] = useState(RESEND_COOLDOWN_SECONDS);
  const [note, setNote] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const timer = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const resend = async () => {
    setSending(true);
    try {
      setNote(await authApi.resendVerification(email));
      setCooldown(RESEND_COOLDOWN_SECONDS);
    } catch (err) {
      setNote(toApiError(err).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <AuthLayout title="Check your inbox" subtitle="One more step before you can sign in.">
      <div className="space-y-5">
        <div className="flex items-start gap-3 rounded-xl bg-brand-light p-4 text-brand dark:bg-blue-500/15">
          <MailOpen className="mt-0.5 h-6 w-6 shrink-0" aria-hidden />
          <p className="text-sm text-ink">
            We sent a verification link to <strong>{email || "your email address"}</strong>. Open it to activate your
            account. The link is valid for 24 hours.
          </p>
        </div>
        <p className="text-sm text-ink-muted">Can't find it? Check your spam or promotions folder.</p>
        {email && (
          <Button variant="secondary" className="w-full" onClick={resend} loading={sending} disabled={cooldown > 0}>
            {cooldown > 0 ? `Resend email in ${cooldown}s` : "Resend verification email"}
          </Button>
        )}
        {note && <p role="status" className="text-sm text-ink-soft">{note}</p>}
        <p className="text-center text-sm text-ink-muted">
          Already verified? <Link to="/user-login" className="font-semibold text-brand hover:underline">Sign in</Link>
        </p>
      </div>
    </AuthLayout>
  );
}
