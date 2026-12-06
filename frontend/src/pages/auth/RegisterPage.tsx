import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Building2 } from "lucide-react";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { SelectField, TextField } from "../../components/ui/Field";
import { FormError } from "../../components/ui/StateViews";
import { PasswordStrengthMeter } from "../../components/domain/PasswordStrengthMeter";
import { authApi } from "../../api/authApi";
import { organizationApi } from "../../api/organizationApi";
import type { InviteLookup } from "../../types/models";
import { SocialButtons } from "../../components/auth/SocialButtons";
import { toApiError } from "../../api/errors";
import { GENDERS } from "../../utils/constants";
import {
  EMAIL_RE, PHONE_RE, USERNAME_RE, hasErrors, numberInRange, passwordStrength, required, type FieldErrors,
} from "../../utils/validation";

interface RegisterForm {
  first_name: string;
  last_name: string;
  username: string;
  email: string;
  phone: string;
  age: string;
  gender: string;
  password: string;
  confirm_password: string;
  invite: string;
}

const EMPTY: RegisterForm = {
  first_name: "", last_name: "", username: "", email: "", phone: "", age: "", gender: "", password: "", confirm_password: "",
  invite: "",
};

export function validateRegistration(f: Omit<RegisterForm, "invite"> & { invite?: string }): FieldErrors<RegisterForm> {
  return {
    first_name: required(f.first_name, "First name"),
    last_name: required(f.last_name, "Last name"),
    username: !f.username.trim()
      ? "Choose a username."
      : USERNAME_RE.test(f.username.trim()) ? undefined : "Use 3–150 letters, numbers or . @ + - _",
    email: !f.email.trim() ? "Enter your email." : EMAIL_RE.test(f.email.trim()) ? undefined : "Enter a valid email address.",
    phone: f.phone.trim() && !PHONE_RE.test(f.phone.trim()) ? "Enter a valid phone number, e.g. +92 300 1234567." : undefined,
    age: numberInRange(f.age, "Age", 13, 120, true),
    gender: f.gender ? undefined : "Select an option.",
    password: !f.password
      ? "Choose a password."
      : passwordStrength(f.password).acceptable ? undefined : "Choose a stronger password (see the checklist).",
    confirm_password: f.confirm_password === f.password ? undefined : "The passwords don't match.",
  };
}

export default function RegisterPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const inviteParam = params.get("invite") ?? "";
  const [form, setForm] = useState<RegisterForm>({ ...EMPTY, invite: inviteParam });
  const [invite, setInvite] = useState<InviteLookup | null>(null);
  const [inviteProblem, setInviteProblem] = useState<string | null>(null);

  // An invite link shows which company the person is joining (and fixes the email for personal invitations).
  useEffect(() => {
    if (!inviteParam) return;
    organizationApi.lookup(inviteParam)
      .then((info) => {
        setInvite(info);
        if (info.email) setForm((f) => ({ ...f, email: info.email }));
      })
      .catch((err) => setInviteProblem(toApiError(err).message));
  }, [inviteParam]);
  const [errors, setErrors] = useState<FieldErrors<RegisterForm>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const field = (name: keyof RegisterForm) => ({
    value: form[name],
    error: errors[name],
    onChange: (e: { target: { value: string } }) => {
      setForm((f) => ({ ...f, [name]: e.target.value }));
      setErrors((er) => ({ ...er, [name]: undefined }));
    },
  });

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const next = validateRegistration(form);
    setErrors(next);
    if (hasErrors(next)) return;

    setSubmitting(true);
    setFormError(null);
    try {
      const email = form.email.trim().toLowerCase();
      const res = await authApi.register({
        ...form,
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        username: form.username.trim(),
        email,
        phone: form.phone.trim(),
        age: Number(form.age),
        invite: form.invite.trim(),
      });
      if (res.data.email_verified) {
        navigate("/user-login", { replace: true, state: { notice: "Account created. Sign in to continue." } });
      } else {
        // Email verification is required: the account becomes usable after the link in the email is opened.
        navigate("/check-email", { replace: true, state: { email } });
      }
    } catch (err) {
      const apiError = toApiError(err);
      // Duplicate username/email and password-policy failures come back as field errors.
      setErrors(apiError.fieldErrors as FieldErrors<RegisterForm>);
      setFormError(Object.keys(apiError.fieldErrors).length ? "Fix the highlighted fields and try again." : apiError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout wide title={invite ? `Join ${invite.organization.name}` : "Create an account"}
      subtitle={invite ? `You've been invited${invite.role === "ADMIN" ? " as an administrator" : ""}. Create your account to join.`
        : "Join your company with its invite link or code, or with your work email. We'll email you a link to verify your address."}>
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {invite && (
          <div className="flex items-center gap-3 rounded-xl border border-line bg-subtle px-3.5 py-3">
            {invite.organization.logo
              ? <img src={invite.organization.logo} alt="" className="h-9 w-9 rounded-lg bg-white object-contain p-0.5" />
              : <span className="rounded-lg p-2 text-white" style={{ background: invite.organization.primary_color }}><Building2 className="h-5 w-5" aria-hidden /></span>}
            <div className="text-sm"><p className="font-semibold">{invite.organization.name}</p>
              <p className="text-ink-muted">{invite.personal ? `Invitation for ${invite.email}` : "Company invite link"}</p></div>
          </div>
        )}
        <FormError message={inviteProblem ?? formError} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="First name" autoComplete="given-name" {...field("first_name")} />
          <TextField label="Last name" autoComplete="family-name" {...field("last_name")} />
        </div>
        <TextField label="Username" autoComplete="username" {...field("username")} />
        <TextField label="Email" type="email" autoComplete="email" readOnly={Boolean(invite?.personal)} {...field("email")} />
        <div className="grid gap-4 sm:grid-cols-[1fr_7rem]">
          <TextField label="Phone" type="tel" autoComplete="tel" hint="Optional" {...field("phone")} />
          <TextField label="Age" type="number" inputMode="numeric" min={13} max={120} {...field("age")} />
        </div>
        <SelectField label="Gender" {...field("gender")}>
          <option value="">Select…</option>
          {GENDERS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
        </SelectField>
        <TextField label="Password" type="password" autoComplete="new-password" {...field("password")} />
        <PasswordStrengthMeter password={form.password} />
        <TextField label="Confirm password" type="password" autoComplete="new-password" {...field("confirm_password")} />
        {!invite && (
          <TextField label="Company invite code" autoComplete="off" hint="From your company administrator. Not needed if your company lets you join with your work email."
            {...field("invite")} />
        )}
        <Button type="submit" size="lg" className="w-full" loading={submitting}>Create account</Button>
        <SocialButtons />
        <p className="text-center text-sm text-ink-muted">
          Already registered? <Link to="/user-login" className="font-semibold text-brand hover:underline">Sign in</Link>
          <span className="mx-2">·</span>
          New company? <Link to="/register-company" className="font-semibold text-brand hover:underline">Register your company</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
