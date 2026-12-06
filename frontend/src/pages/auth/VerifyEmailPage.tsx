import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CheckCircle2, CircleAlert } from "lucide-react";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { TextField } from "../../components/ui/Field";
import { LoadingState } from "../../components/ui/StateViews";
import { authApi } from "../../api/authApi";
import { toApiError } from "../../api/errors";
import { useAuth } from "../../context/AuthContext";

/** Opened from the link in the verification email (/verify-email?token=...). */
export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { status: authStatus, user, setUser } = useAuth();
  const navigate = useNavigate();
  const [state, setState] = useState<"working" | "done" | "failed">(token ? "working" : "failed");
  const [message, setMessage] = useState(token ? "" : "This link is missing its verification code.");
  const [email, setEmail] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true; // React StrictMode runs effects twice in development; verify once
    authApi.verifyEmail(token)
      .then((res) => {
        setState("done");
        setMessage(res.message);
        if (user && res.data.id === user.id) setUser(res.data);
      })
      .catch((err) => {
        setState("failed");
        setMessage(toApiError(err).message);
      });
  }, [token, user, setUser]);

  const resend = async (e: FormEvent) => {
    e.preventDefault();
    try {
      setNote(await authApi.resendVerification(email.trim()));
    } catch (err) {
      setNote(toApiError(err).message);
    }
  };

  return (
    <AuthLayout title="Email verification" subtitle="Confirming your email address.">
      {state === "working" && <LoadingState label="Verifying…" />}
      {state === "done" && (
        <div className="space-y-5">
          <p className="flex items-start gap-2 rounded-xl bg-green-50 p-4 text-sm font-medium text-green-700 dark:bg-green-500/10 dark:text-green-300">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden /> {message}
          </p>
          <Button size="lg" className="w-full" onClick={() => navigate(authStatus === "authenticated" ? "/dashboard" : "/user-login")}>
            {authStatus === "authenticated" ? "Go to dashboard" : "Sign in"}
          </Button>
        </div>
      )}
      {state === "failed" && (
        <form onSubmit={resend} className="space-y-4">
          <p className="flex items-start gap-2 rounded-xl bg-red-50 p-4 text-sm font-medium text-red-700 dark:bg-red-500/10 dark:text-red-300">
            <CircleAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden /> {message}
          </p>
          <TextField label="Your email address" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Button type="submit" variant="secondary" className="w-full" disabled={!email.includes("@")}>Send a new link</Button>
          {note && <p role="status" className="text-sm text-ink-soft">{note}</p>}
        </form>
      )}
    </AuthLayout>
  );
}
