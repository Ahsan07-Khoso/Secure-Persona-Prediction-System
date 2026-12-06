/** Client-side validation. It gives fast feedback; the backend remains the authority. */
export type FieldErrors<T> = Partial<Record<keyof T, string>>;

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
export const USERNAME_RE = /^[\w.@+-]{3,150}$/;
export const PHONE_RE = /^\+?[0-9][0-9\s-]{6,19}$/;

export interface PasswordCheck {
  id: string;
  label: string;
  passed: boolean;
}

export interface PasswordStrength {
  score: 0 | 1 | 2 | 3 | 4;
  label: "Too weak" | "Weak" | "Fair" | "Good" | "Strong";
  checks: PasswordCheck[];
  acceptable: boolean;
}

/**
 * Mirrors Django's validators (min length 8, not all numeric) and adds character-variety hints.
 * "acceptable" means the backend validators are likely to pass; common-password checks happen server-side.
 */
export function passwordStrength(password: string): PasswordStrength {
  const checks: PasswordCheck[] = [
    { id: "length", label: "At least 8 characters", passed: password.length >= 8 },
    { id: "case", label: "Upper and lower case letters", passed: /[a-z]/.test(password) && /[A-Z]/.test(password) },
    { id: "digit", label: "A number", passed: /\d/.test(password) },
    { id: "symbol", label: "A symbol", passed: /[^A-Za-z0-9]/.test(password) },
  ];
  const lengthOk = checks[0].passed;
  const allNumeric = /^\d+$/.test(password);
  let score = checks.filter((c) => c.passed).length as PasswordStrength["score"];
  if (!lengthOk || allNumeric) score = Math.min(score, 1) as PasswordStrength["score"];
  const labels = ["Too weak", "Weak", "Fair", "Good", "Strong"] as const;
  return { score, label: labels[score], checks, acceptable: lengthOk && !allNumeric && score >= 3 };
}

export function required(value: string, label: string): string | undefined {
  return value.trim() ? undefined : `Enter ${label.toLowerCase()}.`;
}

export function numberInRange(raw: string, label: string, min: number, max: number, integer = false): string | undefined {
  if (raw.trim() === "") return `Enter ${label.toLowerCase()}.`;
  const n = Number(raw);
  if (!Number.isFinite(n)) return `${label} must be a number.`;
  if (integer && !Number.isInteger(n)) return `${label} must be a whole number.`;
  if (n < min || n > max) return `${label} must be between ${min} and ${max}.`;
  return undefined;
}

export const hasErrors = <T>(errors: FieldErrors<T>) => Object.values(errors).some(Boolean);
