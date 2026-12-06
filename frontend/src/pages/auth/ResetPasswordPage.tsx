import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { TextField } from "../../components/ui/Field";
import { FormError } from "../../components/ui/StateViews";
import { PasswordStrengthMeter } from "../../components/domain/PasswordStrengthMeter";
import { authApi } from "../../api/authApi";
import { toApiError } from "../../api/errors";
import { passwordStrength } from "../../utils/validation";

/** Opened from the password reset email (/reset-password?uid=...&token=...). */
export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const uid = params.get("uid") ?? "";
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(uid && token ? null : "This reset link is incomplete. Request a new one.");
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!passwordStrength(password).acceptable) {
      setFieldError("Choose a stronger password (see the checklist).");
      return;
    }
    if (password !== confirm) {
      setFieldError("The passwords don't match.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setFieldError(undefined);
    try {
      const message = await authApi.confirmPasswordReset({ uid, token, new_password: password, confirm_password: confirm });
      navigate("/user-login", { replace: true, state: { notice: message } });
    } catch (err) {
      const apiError = toApiError(err);
      setFieldError(apiError.fieldErrors.new_password);
      setError(apiError.fieldErrors.new_password ? null : apiError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout title="Choose a new password" subtitle="Resetting your password signs you out on every device.">
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <FormError message={error} />
        <TextField label="New password" type="password" autoComplete="new-password" value={password}
                   onChange={(e) => { setPassword(e.target.value); setFieldError(undefined); }} error={fieldError} />
        <PasswordStrengthMeter password={password} />
        <TextField label="Confirm new password" type="password" autoComplete="new-password" value={confirm}
                   onChange={(e) => setConfirm(e.target.value)} />
        <Button type="submit" size="lg" className="w-full" loading={submitting} disabled={!uid || !token}>Save new password</Button>
        <p className="text-center text-sm text-ink-muted">
          Link expired? <Link to="/forgot-password" className="font-semibold text-brand hover:underline">Request a new one</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
