import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Building2, Copy, ImageUp, Mail, RefreshCw, ShieldCheck, Trash2, Users, X } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { Badge, type BadgeTone } from "../../components/ui/Badge";
import { SelectField, TextField } from "../../components/ui/Field";
import { ConfirmDialog } from "../../components/ui/ConfirmDialog";
import { ErrorState, FormError, LoadingState } from "../../components/ui/StateViews";
import { organizationApi } from "../../api/organizationApi";
import { toApiError } from "../../api/errors";
import { useAsync } from "../../hooks/useAsync";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDateTime, humanize } from "../../utils/format";
import type { Clearance, Invitation, Organization, Role } from "../../types/models";

const LOGO_MAX = 150 * 1024;
const INVITE_TONE: Record<Invitation["status"], BadgeTone> = { PENDING: "brand", ACCEPTED: "positive", REVOKED: "neutral", EXPIRED: "neutral" };

function Toggle({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 rounded-xl border border-line p-3.5">
      <span><span className="block font-semibold">{label}</span><span className="block text-sm text-ink-muted">{hint}</span></span>
      <input type="checkbox" className="mt-1 h-5 w-5 accent-blue-600" checked={checked} onChange={(e) => onChange(e.target.checked)} />
    </label>
  );
}

function BrandingPanel({ org, onSaved }: { org: Organization; onSaved: (o: Organization) => void }) {
  const toast = useToast();
  const { user, setUser } = useAuth();
  const [name, setName] = useState(org.name);
  const [color, setColor] = useState(org.primary_color);
  const [logo, setLogo] = useState(org.logo);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const pickLogo = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!["image/png", "image/jpeg"].includes(file.type)) { setError("Use a PNG or JPEG image."); return; }
    if (file.size > LOGO_MAX) { setError("The logo must be at most 150 KB."); return; }
    const reader = new FileReader();
    reader.onload = () => { setLogo(String(reader.result)); setError(null); };
    reader.readAsDataURL(file);
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (name.trim().length < 2) { setError("Enter the company name."); return; }
    setSaving(true);
    setError(null);
    try {
      const saved = await organizationApi.update({ name: name.trim(), primary_color: color, logo });
      onSaved(saved);
      if (user?.organization) setUser({ ...user, organization: { ...user.organization, name: saved.name, primary_color: saved.primary_color } });
      toast.success("Branding saved.");
    } catch (err) {
      setError(toApiError(err).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Panel title="Company & branding" description="Shown in the app header, on the invite page and in emails.">
      <form onSubmit={save} className="space-y-4" noValidate>
        <FormError message={error} />
        <TextField label="Company name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1 text-sm font-semibold">Brand colour
            <input type="color" value={color} onChange={(e) => setColor(e.target.value)} className="h-11 w-20 cursor-pointer rounded-xl border border-line bg-surface p-1" />
          </label>
          <div className="flex items-center gap-3">
            {logo ? <img src={logo} alt="Company logo" className="h-12 w-12 rounded-xl border border-line bg-white object-contain p-1" />
              : <span className="rounded-xl p-3 text-white" style={{ background: color }}><Building2 className="h-6 w-6" aria-hidden /></span>}
            <input ref={fileRef} type="file" accept="image/png,image/jpeg" className="hidden" onChange={pickLogo} />
            <Button size="sm" variant="secondary" icon={<ImageUp className="h-4 w-4" aria-hidden />} onClick={() => fileRef.current?.click()}>Upload logo</Button>
            {logo && <Button size="sm" variant="ghost" icon={<X className="h-4 w-4" aria-hidden />} onClick={() => setLogo("")}>Remove</Button>}
          </div>
        </div>
        <p className="text-xs text-ink-muted">PNG or JPEG, up to 150 KB. SVG isn't accepted because it can contain scripts.</p>
        <Button type="submit" loading={saving}>Save branding</Button>
      </form>
    </Panel>
  );
}

function JoiningPanel({ org, onSaved }: { org: Organization; onSaved: (o: Organization) => void }) {
  const toast = useToast();
  const [domains, setDomains] = useState(org.allowed_email_domains.join(", "));
  const [domainSignup, setDomainSignup] = useState(org.allow_domain_signup);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [rotateOpen, setRotateOpen] = useState(false);

  const copy = async (text: string) => {
    try { await navigator.clipboard.writeText(text); toast.success("Copied."); } catch { toast.error("Copy failed: select the text and copy it."); }
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const list = domains.split(/[,\s]+/).map((d) => d.trim()).filter(Boolean);
      onSaved(await organizationApi.update({ allowed_email_domains: list, allow_domain_signup: domainSignup }));
      toast.success("Joining settings saved.");
    } catch (err) {
      const e = toApiError(err);
      setError(Object.values(e.fieldErrors)[0] ?? e.message);
    } finally {
      setSaving(false);
    }
  };

  const rotate = async () => {
    try {
      onSaved(await organizationApi.rotateInviteCode());
      toast.success("New invite link created. The old one no longer works.");
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setRotateOpen(false);
    }
  };

  return (
    <Panel title="How people join" description="Anyone with the link joins as a normal user. Replace it if it leaks.">
      <div className="space-y-4">
        <div className="rounded-xl bg-canvas p-3.5">
          <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Invite link</p>
          <p className="mt-1 break-all font-mono text-sm">{org.invite_link}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" icon={<Copy className="h-4 w-4" aria-hidden />} onClick={() => copy(org.invite_link)}>Copy link</Button>
            <Button size="sm" variant="secondary" icon={<Copy className="h-4 w-4" aria-hidden />} onClick={() => copy(org.invite_code)}>Copy code ({org.invite_code})</Button>
            <Button size="sm" variant="ghost" icon={<RefreshCw className="h-4 w-4" aria-hidden />} onClick={() => setRotateOpen(true)}>Replace</Button>
          </div>
        </div>
        <FormError message={error} />
        <TextField label="Company email domains" value={domains} onChange={(e) => setDomains(e.target.value)}
          placeholder="acme.com, acme.co.uk" hint="Public providers such as gmail.com can't be used." />
        <Toggle label="Let people with these email domains join without an invite" checked={domainSignup} onChange={setDomainSignup}
          hint="They still have to verify the address from their inbox. Google/Facebook/GitHub sign-up also uses this." />
        <Button loading={saving} onClick={save}>Save</Button>
      </div>
      <ConfirmDialog open={rotateOpen} title="Replace the invite link?" confirmLabel="Replace link" danger
        body="Anyone holding the current link or code will no longer be able to join. People who already joined are not affected."
        onConfirm={rotate} onCancel={() => setRotateOpen(false)} />
    </Panel>
  );
}

function PolicyPanel({ org, onSaved }: { org: Organization; onSaved: (o: Organization) => void }) {
  const toast = useToast();
  const [requireMfa, setRequireMfa] = useState(org.require_mfa);
  const [clearance, setClearance] = useState<Clearance>(org.default_clearance);
  const [retention, setRetention] = useState(String(org.log_retention_days));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    const days = Number(retention);
    if (!Number.isInteger(days) || days < 30 || days > 3650) { setError("Keep logs between 30 and 3650 days."); return; }
    setSaving(true);
    setError(null);
    try {
      onSaved(await organizationApi.update({ require_mfa: requireMfa, default_clearance: clearance, log_retention_days: days }));
      toast.success("Security policy saved.");
    } catch (err) {
      setError(toApiError(err).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Panel title="Security policy" description="Applies to every member of the organisation.">
      <div className="space-y-4">
        <FormError message={error} />
        <Toggle label="Require two-factor authentication" checked={requireMfa} onChange={setRequireMfa}
          hint="Members without 2FA are sent to Settings to turn it on and can't use anything else until they do." />
        <SelectField label="Clearance for new members" value={clearance} onChange={(e) => setClearance(e.target.value as Clearance)}
          hint="The highest sensitivity a new member can read in their department. Change it per person in Users.">
          {(["PUBLIC", "INTERNAL", "CONFIDENTIAL"] as Clearance[]).map((c) => <option key={c} value={c}>{humanize(c)}</option>)}
        </SelectField>
        <TextField label="Keep activity logs for (days)" type="number" min={30} max={3650} value={retention}
          onChange={(e) => setRetention(e.target.value)} hint="Older entries are deleted by the daily retention job. Alerts and security events are kept." />
        <Button loading={saving} icon={<ShieldCheck className="h-4 w-4" aria-hidden />} onClick={save}>Save policy</Button>
      </div>
    </Panel>
  );
}

function InvitationsPanel() {
  const toast = useToast();
  const list = useAsync(() => organizationApi.invitations(), []);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("USER");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) { setError("Enter a valid email address."); return; }
    setSending(true);
    setError(null);
    try {
      await organizationApi.invite(email.trim().toLowerCase(), role);
      toast.success(`Invitation sent to ${email.trim()}.`);
      setEmail("");
      list.reload();
    } catch (err) {
      const apiError = toApiError(err);
      setError(Object.values(apiError.fieldErrors)[0] ?? apiError.message);
    } finally {
      setSending(false);
    }
  };

  const cancel = async (inv: Invitation) => {
    try {
      await organizationApi.cancelInvitation(inv.id);
      list.reload();
    } catch (err) {
      toast.error(toApiError(err).message);
    }
  };

  return (
    <Panel title="Invite by email" description="A personal link for one address, valid for 7 days. Accepting it also verifies the email.">
      <form onSubmit={send} noValidate className="flex flex-wrap items-end gap-3">
        <TextField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} wrapperClassName="min-w-[14rem] flex-1" />
        <SelectField label="Role" value={role} onChange={(e) => setRole(e.target.value as Role)}>
          <option value="USER">User</option>
          <option value="ADMIN">Administrator</option>
        </SelectField>
        <Button type="submit" loading={sending} icon={<Mail className="h-4 w-4" aria-hidden />}>Send invitation</Button>
      </form>
      <div className="mt-3"><FormError message={error} /></div>
      <div className="mt-4">
        {list.error ? <ErrorState error={list.error} onRetry={list.reload} /> : !list.data ? <LoadingState /> : list.data.length === 0 ? (
          <p className="text-sm text-ink-muted">No invitations sent yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {list.data.map((inv) => (
              <li key={inv.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5 text-sm">
                <span className="min-w-0"><strong className="break-all">{inv.email}</strong> <span className="text-ink-muted">· {humanize(inv.role)}</span>
                  <span className="block text-xs text-ink-muted">Sent {formatDateTime(inv.created_at)}{inv.invited_by ? ` by ${inv.invited_by}` : ""}</span></span>
                <span className="flex items-center gap-2">
                  <Badge tone={INVITE_TONE[inv.status]}>{humanize(inv.status)}</Badge>
                  {inv.status === "PENDING" && (
                    <Button size="sm" variant="ghost" aria-label={`Cancel invitation for ${inv.email}`}
                      icon={<Trash2 className="h-4 w-4" aria-hidden />} onClick={() => cancel(inv)} />
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Panel>
  );
}

export default function OrganizationPage() {
  const org = useAsync(() => organizationApi.current() as Promise<Organization>, []);
  const [data, setData] = useState<Organization | null>(null);
  useEffect(() => { if (org.data) setData(org.data); }, [org.data]);

  if (org.error) return <ErrorState error={org.error} onRetry={org.reload} />;
  if (!data) return <LoadingState />;
  return (
    <>
      <PageHeader title="Organization" description="Your company's workspace: branding, who can join, and the security policy for every member."
        actions={<span className="flex items-center gap-2 rounded-xl bg-subtle px-3 py-2 text-sm font-semibold">
          <Users className="h-4 w-4" aria-hidden /> {data.member_count} member{data.member_count === 1 ? "" : "s"}
          {data.seats_left !== null && <span className="font-normal text-ink-muted">· {data.seats_left} seat{data.seats_left === 1 ? "" : "s"} left on {humanize(data.plan)}</span>}
        </span>} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <BrandingPanel key={`b${data.id}`} org={data} onSaved={setData} />
        <JoiningPanel key={`j${data.invite_code}`} org={data} onSaved={setData} />
        <InvitationsPanel />
        <PolicyPanel key={`p${data.id}`} org={data} onSaved={setData} />
      </div>
    </>
  );
}
