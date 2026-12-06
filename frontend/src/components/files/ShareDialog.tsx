import { useEffect, useState } from "react";
import { Check, Lock, Search, Send } from "lucide-react";
import { Modal } from "../ui/Modal";
import { Button } from "../ui/Button";
import { SelectField, TextAreaField } from "../ui/Field";
import { FormError } from "../ui/StateViews";
import { SensitivityBadge } from "../domain/StatusBadges";
import { fileApi } from "../../api/fileApi";
import { toApiError } from "../../api/errors";
import { useDebounce } from "../../hooks/useDebounce";
import { useToast } from "../../context/ToastContext";
import { humanize } from "../../utils/format";
import type { Colleague, ProtectedFile } from "../../types/models";
import { cn } from "../../utils/cn";

const EXPIRY = [
  { value: "", label: "No expiry" }, { value: "1", label: "1 day" }, { value: "7", label: "7 days" },
  { value: "30", label: "30 days" }, { value: "90", label: "90 days" },
];
const LIMITS = [
  { value: "", label: "Unlimited" }, { value: "1", label: "1 download" }, { value: "3", label: "3 downloads" },
  { value: "10", label: "10 downloads" },
];

/**
 * Send a protected file to colleagues. The data protection policy is checked on the server: if any
 * recipient isn't allowed to read the file (clearance, department), nothing is shared and the
 * attempt is recorded as a security event.
 */
export function ShareDialog({ file, onClose, onShared }: { file: ProtectedFile; onClose: () => void; onShared?: () => void }) {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const debounced = useDebounce(search);
  const [people, setPeople] = useState<Colleague[]>([]);
  const [chosen, setChosen] = useState<Map<number, Colleague>>(new Map());
  const [message, setMessage] = useState("");
  const [expiry, setExpiry] = useState("7");
  const [limit, setLimit] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    let active = true;
    fileApi.colleagues(debounced.trim()).then((p) => active && setPeople(p)).catch(() => active && setPeople([]));
    return () => { active = false; };
  }, [debounced]);

  const toggle = (c: Colleague) => setChosen((prev) => {
    const next = new Map(prev);
    if (next.has(c.id)) next.delete(c.id); else next.set(c.id, c);
    return next;
  });

  const send = async () => {
    if (!chosen.size) { setError("Choose at least one person."); return; }
    setSending(true);
    setError(null);
    try {
      await fileApi.share(file.id, {
        recipients: [...chosen.keys()], message: message.trim(),
        expires_in_days: expiry ? Number(expiry) : null, max_downloads: limit ? Number(limit) : null,
      });
      toast.success(`${file.original_filename} shared with ${[...chosen.values()].map((c) => c.name).join(", ")}.`);
      onShared?.();
      onClose();
    } catch (err) {
      setError(toApiError(err).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <Modal open size="lg" title={`Share ${file.original_filename}`} onClose={onClose}
      footer={<>
        <Button variant="secondary" onClick={onClose} disabled={sending}>Cancel</Button>
        <Button icon={<Send className="h-4 w-4" aria-hidden />} loading={sending} onClick={send}>
          Share{chosen.size ? ` with ${chosen.size}` : ""}
        </Button>
      </>}>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-sm text-ink-soft">
          <SensitivityBadge level={file.sensitivity} />
          {file.department && <span>Restricted to {file.department}</span>}
          <span className="flex items-center gap-1"><Lock className="h-3.5 w-3.5" aria-hidden /> Recipients sign in to open it; every download is recorded.</span>
        </div>
        <FormError message={error} />
        <label className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2.5">
          <Search className="h-4 w-4 text-ink-muted" aria-hidden />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search colleagues by name, username or department"
            aria-label="Search colleagues" className="flex-1 bg-transparent text-sm outline-none" />
        </label>
        <ul className="max-h-56 divide-y divide-line overflow-y-auto rounded-xl border border-line" aria-label="Colleagues">
          {people.length === 0 && <li className="p-3 text-sm text-ink-muted">No colleagues found.</li>}
          {people.map((c) => {
            const on = chosen.has(c.id);
            return (
              <li key={c.id}>
                <button type="button" onClick={() => toggle(c)} aria-pressed={on}
                  className={cn("flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-sm hover:bg-subtle", on && "bg-brand-light dark:bg-blue-500/10")}>
                  <span className="min-w-0">
                    <span className="block font-semibold">{c.name} <span className="font-normal text-ink-muted">@{c.username}</span></span>
                    <span className="block text-xs text-ink-muted">{c.department || "No department"} · {humanize(c.clearance)} clearance{c.role === "ADMIN" ? " · admin" : ""}</span>
                  </span>
                  <span className={cn("flex h-5 w-5 shrink-0 items-center justify-center rounded-md border", on ? "border-brand bg-brand text-white" : "border-line")}>
                    {on && <Check className="h-3.5 w-3.5" aria-hidden />}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        <TextAreaField label="Message" hint="Optional" maxLength={500} value={message} onChange={(e) => setMessage(e.target.value)} />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label="Access expires" value={expiry} onChange={(e) => setExpiry(e.target.value)}>
            {EXPIRY.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </SelectField>
          <SelectField label="Download limit" value={limit} onChange={(e) => setLimit(e.target.value)}>
            {LIMITS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </SelectField>
        </div>
      </div>
    </Modal>
  );
}
