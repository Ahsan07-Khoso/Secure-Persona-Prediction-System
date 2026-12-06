import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PageHeader } from "../components/ui/PageHeader";
import { Panel } from "../components/ui/Panel";
import { Button } from "../components/ui/Button";
import { SelectField, TextField } from "../components/ui/Field";
import { ErrorState, FormError, LoadingState } from "../components/ui/StateViews";
import { ActiveBadge, RoleBadge } from "../components/domain/StatusBadges";
import { PasswordStrengthMeter } from "../components/domain/PasswordStrengthMeter";
import { authApi } from "../api/authApi";
import { securityApi } from "../api/securityApi";
import { toApiError } from "../api/errors";
import { useAsync } from "../hooks/useAsync";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { GENDERS } from "../utils/constants";
import { formatDate, formatDateTime, formatNumber } from "../utils/format";
import {
  EMAIL_RE, PHONE_RE, hasErrors, numberInRange, passwordStrength, required, type FieldErrors,
} from "../utils/validation";
import type { User } from "../types/models";
import { Badge } from "../components/ui/Badge";
import { TwoFactorPanel } from "../components/security/TwoFactorPanel";
import { SessionsPanel } from "../components/security/SessionsPanel";
import { RiskSummary } from "../components/security/RiskCard";

interface ProfileForm { first_name: string; last_name: string; email: string; phone: string; age: string; gender: string }
interface PasswordForm { old_password: string; new_password: string; confirm_password: string }

const toForm = (u: User): ProfileForm => ({
  first_name: u.first_name, last_name: u.last_name, email: u.email, phone: u.phone, age: u.age?.toString() ?? "", gender: u.gender,
});

function ProfileSection({ user }: { user: User }) {
  const { setUser } = useAuth();
  const toast = useToast();
  const [form, setForm] = useState<ProfileForm>(() => toForm(user));
  const [errors, setErrors] = useState<FieldErrors<ProfileForm>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const field = (name: keyof ProfileForm) => ({
    value: form[name],
    error: errors[name],
    onChange: (e: { target: { value: string } }) => {
      setForm((f) => ({ ...f, [name]: e.target.value }));
      setErrors((er) => ({ ...er, [name]: undefined }));
    },
  });

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const next: FieldErrors<ProfileForm> = {
      first_name: required(form.first_name, "First name"),
      last_name: required(form.last_name, "Last name"),
      email: EMAIL_RE.test(form.email.trim()) ? undefined : "Enter a valid email address.",
      phone: form.phone.trim() && !PHONE_RE.test(form.phone.trim()) ? "Enter a valid phone number." : undefined,
      age: form.age ? numberInRange(form.age, "Age", 13, 120, true) : undefined,
    };
    setErrors(next);
    if (hasErrors(next)) return;
    setSaving(true);
    setFormError(null);
    try {
      const res = await authApi.updateProfile({
        first_name: form.first_name.trim(), last_name: form.last_name.trim(), email: form.email.trim().toLowerCase(),
        phone: form.phone.trim(), age: form.age ? Number(form.age) : null, gender: form.gender,
      });
      setUser(res.data);
      setForm(toForm(res.data));
      toast.success(res.message || "Profile saved.");
    } catch (err) {
      const apiError = toApiError(err);
      setErrors(apiError.fieldErrors as FieldErrors<ProfileForm>);
      setFormError(Object.keys(apiError.fieldErrors).length ? null : apiError.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Panel title="Profile" description="Your name and contact details.">
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <FormError message={formError} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="First name" autoComplete="given-name" {...field("first_name")} />
          <TextField label="Last name" autoComplete="family-name" {...field("last_name")} />
          <TextField label="Email" type="email" autoComplete="email" {...field("email")} />
          <TextField label="Phone" type="tel" autoComplete="tel" {...field("phone")} />
          <TextField label="Age" type="number" inputMode="numeric" {...field("age")} />
          <SelectField label="Gender" {...field("gender")}>
            <option value="">Not specified</option>
            {GENDERS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
          </SelectField>
        </div>
        <Button type="submit" loading={saving}>Save profile</Button>
      </form>
    </Panel>
  );
}

function PasswordSection({ user }: { user: User }) {
  const toast = useToast();
  const [form, setForm] = useState<PasswordForm>({ old_password: "", new_password: "", confirm_password: "" });
  const [errors, setErrors] = useState<FieldErrors<PasswordForm>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const field = (name: keyof PasswordForm) => ({
    value: form[name],
    error: errors[name],
    onChange: (e: { target: { value: string } }) => {
      setForm((f) => ({ ...f, [name]: e.target.value }));
      setErrors((er) => ({ ...er, [name]: undefined }));
    },
  });

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const next: FieldErrors<PasswordForm> = {
      old_password: form.old_password ? undefined : "Enter your current password.",
      new_password: passwordStrength(form.new_password).acceptable
        ? form.new_password === form.old_password ? "Choose a password different from the current one." : undefined
        : "Choose a stronger password (see the checklist).",
      confirm_password: form.confirm_password === form.new_password ? undefined : "The passwords don't match.",
    };
    setErrors(next);
    if (hasErrors(next)) return;
    setSaving(true);
    setFormError(null);
    try {
      await authApi.changePassword(form);
      setForm({ old_password: "", new_password: "", confirm_password: "" });
      toast.success("Password changed. Other devices have been signed out.");
    } catch (err) {
      const apiError = toApiError(err);
      setErrors(apiError.fieldErrors as FieldErrors<PasswordForm>);
      setFormError(Object.keys(apiError.fieldErrors).length ? null : apiError.message);
    } finally {
      setSaving(false);
    }
  };

  if (!user.has_password) {
    return (
      <Panel title="Password" description="You signed up with a social account, so there's no password yet.">
        <p className="text-sm text-ink-soft">
          To also sign in with an email and password, <Link to="/forgot-password" className="font-semibold text-brand hover:underline">set a password by email</Link>.
        </p>
      </Panel>
    );
  }

  return (
    <Panel title="Change password" description="Changing your password signs out your other sessions.">
      <form onSubmit={onSubmit} noValidate className="max-w-md space-y-4">
        <FormError message={formError} />
        <TextField label="Current password" type="password" autoComplete="current-password" {...field("old_password")} />
        <TextField label="New password" type="password" autoComplete="new-password" {...field("new_password")} />
        <PasswordStrengthMeter password={form.new_password} />
        <TextField label="Confirm new password" type="password" autoComplete="new-password" {...field("confirm_password")} />
        <Button type="submit" loading={saving}>Change password</Button>
      </form>
    </Panel>
  );
}

function AccountSection({ user }: { user: User }) {
  const behavior = useAsync(() => securityApi.myBehavior(), []);
  const risk = useAsync(() => securityApi.myRisk(), []);
  return (
    <Panel title="Account and security">
      <dl className="space-y-3 text-sm">
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Username</dt><dd className="font-medium">{user.username}</dd></div>
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Role</dt><dd><RoleBadge role={user.role} /></dd></div>
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Email</dt><dd>
          {user.email_verified ? <Badge tone="positive">Verified</Badge> : <Badge tone="medium">Not verified</Badge>}
        </dd></div>
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Department</dt><dd>{user.department || "—"}</dd></div>
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Clearance</dt><dd><Badge tone="neutral">{user.clearance}</Badge></dd></div>
        {user.social_providers.length > 0 && (
          <div className="flex justify-between gap-4"><dt className="text-ink-muted">Linked sign-in</dt>
            <dd>{user.social_providers.map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join(", ")}</dd></div>
        )}
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Account status</dt><dd><ActiveBadge active={user.is_active} locked={user.is_locked} /></dd></div>
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Last sign-in</dt><dd>{formatDateTime(user.last_login)}</dd></div>
        <div className="flex justify-between gap-4"><dt className="text-ink-muted">Member since</dt><dd>{formatDate(user.created_at)}</dd></div>
      </dl>
      <div className="mt-6 border-t border-line pt-4">
        <h3 className="text-sm font-semibold">Your activity in the last 24 hours</h3>
        {behavior.error ? <ErrorState error={behavior.error} onRetry={behavior.reload} /> : !behavior.data ? <LoadingState /> : (
          <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
            {([
              ["Sign-ins", behavior.data.indicators.logins],
              ["Failed sign-ins", behavior.data.indicators.failed_logins],
              ["Downloads", behavior.data.indicators.downloads],
              ["Uploads", behavior.data.indicators.uploads],
              ["Predictions", behavior.data.indicators.predictions],
              ["Distinct IP addresses", behavior.data.indicators.distinct_ips],
            ] as const).map(([label, value]) => (
              <div key={label} className="rounded-md bg-canvas px-3 py-2">
                <dt className="text-xs text-ink-muted">{label}</dt>
                <dd className="text-lg font-semibold tabular-nums">{formatNumber(value)}</dd>
              </div>
            ))}
          </dl>
        )}
        <p className="mt-3 text-xs text-ink-muted">If you see sign-ins you don't recognise, change your password and tell an administrator.</p>
      </div>
      <div className="mt-6 border-t border-line pt-4">
        <h3 className="mb-3 text-sm font-semibold">Your risk score</h3>
        {risk.error ? <ErrorState error={risk.error} onRetry={risk.reload} /> : !risk.data ? <LoadingState /> : <RiskSummary risk={risk.data} />}
      </div>
    </Panel>
  );
}

function NotificationsSection({ user }: { user: User }) {
  const { setUser } = useAuth();
  const toast = useToast();
  const [saving, setSaving] = useState(false);
  const toggle = async () => {
    setSaving(true);
    try {
      setUser(await authApi.updatePreferences({ email_alerts: !user.email_alerts }));
      toast.success(user.email_alerts ? "Alert emails turned off." : "Alert emails turned on.");
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <Panel title="Notifications" description="Security alert emails for administrators.">
      <label className="flex items-start gap-3 text-sm">
        <input type="checkbox" className="mt-1 h-4 w-4" checked={user.email_alerts} onChange={toggle} disabled={saving || !user.email_verified} />
        <span>
          <span className="font-semibold">Email me about high and critical alerts</span>
          <span className="block text-ink-muted">
            {user.email_verified ? `Sent to ${user.email}.` : "Verify your email address to receive alert emails."}
          </span>
        </span>
      </label>
    </Panel>
  );
}

export default function SettingsPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  if (!user) return <LoadingState />;
  const mustSetUp2fa = Boolean(user.organization?.require_mfa && !user.mfa_enabled);
  return (
    <>
      <PageHeader title="Settings" description="Manage your profile, password, two-factor authentication and signed-in devices." />
      {(mustSetUp2fa || params.get("setup2fa")) && !user.mfa_enabled && (
        <p role="status" className="mb-5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">
          {user.organization?.name ?? "Your organisation"} requires two-factor authentication. Use <strong>Turn on</strong> under
          Two-factor authentication below; everything else unlocks as soon as it's on.
        </p>
      )}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <ProfileSection user={user} />
          <PasswordSection user={user} />
          <TwoFactorPanel user={user} />
          <SessionsPanel />
        </div>
        <div className="space-y-6">
          <AccountSection user={user} />
          {user.role === "ADMIN" && <NotificationsSection user={user} />}
        </div>
      </div>
    </>
  );
}
