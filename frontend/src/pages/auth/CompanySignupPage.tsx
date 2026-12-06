import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Building2, Lock, ShieldCheck, Users } from "lucide-react";
import { AuthLayout } from "../../layouts/AuthLayout";
import { Button } from "../../components/ui/Button";
import { SelectField, TextField } from "../../components/ui/Field";
import { FormError } from "../../components/ui/StateViews";
import { PasswordStrengthMeter } from "../../components/domain/PasswordStrengthMeter";
import { organizationApi } from "../../api/organizationApi";
import { toApiError } from "../../api/errors";
import { GENDERS } from "../../utils/constants";
import { hasErrors, type FieldErrors } from "../../utils/validation";
import { validateRegistration } from "./RegisterPage";

interface CompanyForm {
  organization_name: string;
  first_name: string;
  last_name: string;
  username: string;
  email: string;
  phone: string;
  age: string;
  gender: string;
  password: string;
  confirm_password: string;
}

const EMPTY: CompanyForm = {
  organization_name: "", first_name: "", last_name: "", username: "", email: "", phone: "", age: "", gender: "",
  password: "", confirm_password: "",
};

const PERKS = [
  { icon: Lock, text: "Every file encrypted with AES-256" },
  { icon: Users, text: "Invite your team by link or email" },
  { icon: ShieldCheck, text: "Leak detection and alerts from day one" },
];

/** Self-service onboarding: a company and its first administrator. */
export default function CompanySignupPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState<CompanyForm>(EMPTY);
  const [errors, setErrors] = useState<FieldErrors<CompanyForm>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const field = (name: keyof CompanyForm) => ({
    value: form[name],
    error: errors[name],
    onChange: (e: { target: { value: string } }) => {
      setForm((f) => ({ ...f, [name]: e.target.value }));
      setErrors((er) => ({ ...er, [name]: undefined }));
    },
  });

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const next: FieldErrors<CompanyForm> = {
      ...validateRegistration(form),
      organization_name: form.organization_name.trim().length >= 2 ? undefined : "Enter your company's name.",
    };
    setErrors(next);
    if (hasErrors(next)) return;
    setSubmitting(true);
    setFormError(null);
    try {
      const email = form.email.trim().toLowerCase();
      const res = await organizationApi.signup({
        ...form, organization_name: form.organization_name.trim(), first_name: form.first_name.trim(),
        last_name: form.last_name.trim(), username: form.username.trim(), email, phone: form.phone.trim(), age: Number(form.age),
      });
      if (res.data.user.email_verified) {
        navigate("/admin-login", { replace: true, state: { notice: `${res.data.organization.name} is ready. Sign in as its administrator.` } });
      } else {
        navigate("/check-email", { replace: true, state: { email } });
      }
    } catch (err) {
      const apiError = toApiError(err);
      setErrors(apiError.fieldErrors as FieldErrors<CompanyForm>);
      setFormError(Object.keys(apiError.fieldErrors).length ? "Fix the highlighted fields and try again." : apiError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout wide title="Register your company" subtitle="Create your organisation's secure workspace. You'll be its first administrator.">
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <ul className="grid gap-2 rounded-xl border border-line bg-subtle p-3 text-sm sm:grid-cols-3">
          {PERKS.map(({ icon: Icon, text }) => (
            <li key={text} className="flex items-center gap-2 text-ink-soft"><Icon className="h-4 w-4 shrink-0 text-brand" aria-hidden />{text}</li>
          ))}
        </ul>
        <FormError message={formError} />
        <TextField label="Company name" autoComplete="organization" {...field("organization_name")} />
        <p className="flex items-center gap-2 pt-1 text-sm font-semibold text-ink-soft"><Building2 className="h-4 w-4" aria-hidden /> Administrator account</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="First name" autoComplete="given-name" {...field("first_name")} />
          <TextField label="Last name" autoComplete="family-name" {...field("last_name")} />
        </div>
        <TextField label="Username" autoComplete="username" {...field("username")} />
        <TextField label="Work email" type="email" autoComplete="email" {...field("email")} />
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
        <Button type="submit" size="lg" className="w-full" loading={submitting}>Create company</Button>
        <p className="text-center text-sm text-ink-muted">
          Joining an existing company? <Link to="/register" className="font-semibold text-brand hover:underline">Use your invite</Link>
        </p>
      </form>
    </AuthLayout>
  );
}
