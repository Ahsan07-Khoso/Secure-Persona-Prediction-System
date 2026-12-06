import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Eye, EyeOff, MailCheck } from "lucide-react";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { TextField } from "../../components/ui/Field";
import { FormError } from "../../components/ui/StateViews";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { toApiError } from "../../api/errors";
import { authApi } from "../../api/authApi";
import { SocialButtons, socialErrorMessage } from "../../components/auth/SocialButtons";
import { hasErrors, required, type FieldErrors } from "../../utils/validation";

interface LoginForm { identifier: string; password: string }

export function loginErrorMessage(code: string, fallback: string): string {
  switch (code) {
    case "ACCOUNT_LOCKED":
      return "This account is temporarily locked after repeated failed sign-ins. Try again later or contact an administrator.";
    case "AUTHENTICATION_FAILED":
      return "The username/email or password is incorrect.";
    case "ACCOUNT_DISABLED":
      return "This account has been deactivated. Contact an administrator.";
    case "EMAIL_NOT_VERIFIED":
      return "Confirm your email address first. We sent a verification link when you signed up.";
    case "MFA_INVALID":
      return "That code isn't valid. Enter the current 6-digit code from your authenticator app.";
    default:
      return fallback;
  }
}

type Variant = "admin" | "user" | "default";

const COPY: Record<Variant, { title: string; subtitle: string; button: string }> = {
  admin: { title: "Admin Login", subtitle: "Login as system administrator", button: "Login as Admin" },
  user: { title: "User Login", subtitle: "Login as normal system user", button: "Login as User" },
  default: { title: "Sign in", subtitle: "Use your username or email address.", button: "Sign in" },
};

export default function LoginPage({ variant = "default" }: { variant?: Variant }) {
  const copy = COPY[variant];
  const { login } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const state = (location.state ?? {}) as { from?: string; notice?: string };
  const [params] = useSearchParams();
  const socialError = socialErrorMessage(params.get("social_error"));
  const [unverified, setUnverified] = useState(false);
  const [resendNote, setResendNote] = useState<string | null>(null);

  const [form, setForm] = useState<LoginForm>({ identifier: "", password: "" });
  const [errors, setErrors] = useState<FieldErrors<LoginForm>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const update = (field: keyof LoginForm, value: string) => {
    setForm((f) => ({ ...f, [field]: value }));
    setErrors((e) => ({ ...e, [field]: undefined }));
  };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const next: FieldErrors<LoginForm> = {
      identifier: required(form.identifier, "Username or email"),
      password: form.password ? undefined : "Enter your password.",
    };
    setErrors(next);
    if (hasErrors(next)) return;

    setSubmitting(true);
    setFormError(null);
    setUnverified(false);
    setResendNote(null);
    const target = state.from && !["/login", "/admin-login", "/user-login"].includes(state.from) ? state.from : "/dashboard";
    try {
      const outcome = await login(form.identifier.trim(), form.password);
      if (outcome.kind === "mfa_required") {
        navigate("/login/2fa", { state: { ticket: outcome.ticket, next: target, variant } });
        return;
      }
      const me = outcome.user;
      // The role comes from the server. Using the other login page is harmless: the user simply
      // lands on the panel their real role allows, with a note.
      if (variant === "admin" && me.role !== "ADMIN") toast.error("This account isn't an administrator; opening the user panel.");
      else toast.success(me.role === "ADMIN" ? "Admin login successful" : "Login successful");
      navigate(target, { replace: true });
    } catch (err) {
      const apiError = toApiError(err);
      setFormError(loginErrorMessage(apiError.code, apiError.message));
      setUnverified(apiError.code === "EMAIL_NOT_VERIFIED");
      setForm((f) => ({ ...f, password: "" }));
    } finally {
      setSubmitting(false);
    }
  };

  const resend = async () => {
    const value = form.identifier.trim();
    if (!value.includes("@")) {
      setResendNote("Enter your email address above (not your username), then click resend.");
      return;
    }
    try {
      setResendNote(await authApi.resendVerification(value));
    } catch (err) {
      setResendNote(toApiError(err).message);
    }
  };

  return (
    <AuthLayout title={copy.title} subtitle={copy.subtitle}>
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        {state.notice && (
          <p role="status" className="rounded-xl border border-green-200 bg-green-50 px-3.5 py-3 text-sm font-medium text-green-700 dark:border-green-500/30 dark:bg-green-500/10 dark:text-green-300">{state.notice}</p>
        )}
        <FormError message={formError ?? socialError} />
        {unverified && (
          <div className="rounded-xl border border-blue-200 bg-blue-50 px-3.5 py-3 text-sm text-blue-800 dark:border-blue-500/30 dark:bg-blue-500/10 dark:text-blue-200">
            <button type="button" onClick={resend} className="inline-flex items-center gap-1.5 font-semibold hover:underline">
              <MailCheck className="h-4 w-4" aria-hidden /> Resend verification email
            </button>
            {resendNote && <p className="mt-1.5">{resendNote}</p>}
          </div>
        )}
        <TextField
          label="Username or email"
          placeholder={variant === "admin" ? "Admin email or username" : "Email or username"}
          autoComplete="username"
          value={form.identifier}
          onChange={(e) => update("identifier", e.target.value)}
          error={errors.identifier}
          autoFocus
        />
        <div className="relative">
          <TextField
            label="Password"
            placeholder="Password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            value={form.password}
            onChange={(e) => update("password", e.target.value)}
            error={errors.password}
            className="pr-10"
          />
          <button
            type="button"
            onClick={() => setShowPassword((s) => !s)}
            className="absolute right-2 top-[34px] rounded-lg p-1.5 text-ink-muted hover:text-ink"
            aria-label={showPassword ? "Hide password" : "Show password"}
          >
            {showPassword ? <EyeOff className="h-4 w-4" aria-hidden /> : <Eye className="h-4 w-4" aria-hidden />}
          </button>
        </div>
        <div className="-mt-2 text-right">
          <Link to="/forgot-password" className="text-sm font-semibold text-brand hover:underline">Forgot password?</Link>
        </div>
        <Button type="submit" size="lg" className="w-full" loading={submitting}>{copy.button}</Button>
        <SocialButtons next={state.from && state.from.startsWith("/") ? state.from : "/dashboard"} />
        <p className="text-center text-sm text-ink-muted">
          {variant === "admin" ? (
            <>Not an administrator? <Link to="/user-login" className="font-semibold text-brand hover:underline">User login</Link></>
          ) : (
            <>No account yet? <Link to="/register" className="font-semibold text-brand hover:underline">Create one</Link></>
          )}
        </p>
      </form>
    </AuthLayout>
  );
}
