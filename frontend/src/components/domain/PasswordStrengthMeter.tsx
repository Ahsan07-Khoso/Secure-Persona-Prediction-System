import { Check, X } from "lucide-react";
import { cn } from "../../utils/cn";
import { passwordStrength } from "../../utils/validation";

const BAR = ["bg-red-500", "bg-red-500", "bg-amber-500", "bg-blue-500", "bg-green-500"];

export function PasswordStrengthMeter({ password }: { password: string }) {
  if (!password) return null;
  const result = passwordStrength(password);
  return (
    <div className="space-y-2" aria-live="polite">
      <div className="flex items-center gap-3">
        <div className="flex h-1.5 flex-1 gap-1" aria-hidden>
          {[1, 2, 3, 4].map((i) => (
            <span key={i} className={cn("flex-1 rounded-full", i <= result.score ? BAR[result.score] : "bg-line")} />
          ))}
        </div>
        <span className="w-16 text-right text-xs font-medium text-ink-soft">{result.label}</span>
      </div>
      <ul className="grid grid-cols-1 gap-1 text-xs sm:grid-cols-2">
        {result.checks.map((c) => (
          <li key={c.id} className={cn("flex items-center gap-1.5", c.passed ? "text-positive" : "text-ink-muted")}>
            {c.passed ? <Check className="h-3.5 w-3.5" aria-hidden /> : <X className="h-3.5 w-3.5" aria-hidden />}
            {c.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
