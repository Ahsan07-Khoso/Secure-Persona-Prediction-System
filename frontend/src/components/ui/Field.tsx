import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { cn } from "../../utils/cn";

// Inputs from the prototype: 12px radius, roomy padding, soft border, blue border on focus.
const CONTROL =
  "block w-full rounded-xl border bg-surface px-3.5 text-[15px] text-ink placeholder:text-ink-muted/80 " +
  "focus:border-brand-bright focus:outline-none focus:ring-4 focus:ring-brand/10 disabled:bg-subtle disabled:text-ink-muted";

interface FieldProps {
  label: string;
  error?: string;
  hint?: ReactNode;
  required?: boolean;
  className?: string;
  children: (controlProps: { id: string; "aria-invalid": boolean; "aria-describedby"?: string; className: string }) => ReactNode;
}

/** Label + control + hint/error, with the accessibility wiring done once. */
export function Field({ label, error, hint, required, className, children }: FieldProps) {
  const id = useId();
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={id} className="block text-sm font-semibold text-ink-soft">
        {label}
        {required && <span className="text-severity-critical"> *</span>}
      </label>
      {children({
        id,
        "aria-invalid": Boolean(error),
        "aria-describedby": describedBy,
        className: cn(CONTROL, error ? "border-severity-critical" : "border-line"),
      })}
      {error ? (
        <p id={`${id}-error`} className="text-xs text-severity-critical">{error}</p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-xs text-ink-muted">{hint}</p>
      ) : null}
    </div>
  );
}

type Common = { label: string; error?: string; hint?: ReactNode; wrapperClassName?: string };

export function TextField({ label, error, hint, wrapperClassName, required, className, ...rest }: Common & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <Field label={label} error={error} hint={hint} required={required} className={wrapperClassName}>
      {(p) => <input {...rest} {...p} required={required} className={cn(p.className, "h-12", className)} />}
    </Field>
  );
}

export function SelectField({ label, error, hint, wrapperClassName, required, className, children, ...rest }: Common & SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <Field label={label} error={error} hint={hint} required={required} className={wrapperClassName}>
      {(p) => (
        <select {...rest} {...p} required={required} className={cn(p.className, "h-12 pr-8", className)}>
          {children}
        </select>
      )}
    </Field>
  );
}

export function TextAreaField({ label, error, hint, wrapperClassName, required, className, ...rest }: Common & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <Field label={label} error={error} hint={hint} required={required} className={wrapperClassName}>
      {(p) => <textarea {...rest} {...p} required={required} className={cn(p.className, "min-h-[90px] py-3", className)} />}
    </Field>
  );
}

/** Compact unlabeled-looking control for filter bars (still has an accessible label). */
export function FilterSelect({ label, className, children, ...rest }: { label: string } & SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <label className="flex min-w-[9rem] flex-col gap-1 text-xs font-semibold text-ink-muted">
      {label}
      <select {...rest} className={cn(CONTROL, "h-10 border-line pr-8 text-sm", className)}>
        {children}
      </select>
    </label>
  );
}

export function FilterInput({ label, className, ...rest }: { label: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="flex min-w-[9rem] flex-col gap-1 text-xs font-semibold text-ink-muted">
      {label}
      <input {...rest} className={cn(CONTROL, "h-10 border-line text-sm", className)} />
    </label>
  );
}
