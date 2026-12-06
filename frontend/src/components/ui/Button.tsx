import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { cn } from "../../utils/cn";

type Variant = "primary" | "success" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const VARIANTS: Record<Variant, string> = {
  primary: "gradient-primary text-white font-bold lift disabled:opacity-60",
  success: "gradient-success text-white font-bold lift disabled:opacity-60",
  danger: "gradient-danger text-white font-bold lift disabled:opacity-60",
  secondary: "border border-line bg-subtle text-ink font-semibold hover:bg-hover lift disabled:text-ink-muted",
  ghost: "text-ink-soft font-semibold hover:bg-subtle hover:text-ink disabled:text-ink-muted",
};
const SIZES: Record<Size, string> = {
  sm: "h-9 px-3 text-sm gap-1.5 rounded-[10px]",
  md: "h-11 px-[18px] text-[15px] gap-2 rounded-xl",
  lg: "h-[52px] px-6 text-base gap-2 rounded-[14px]",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}

export function Button({ variant = "primary", size = "md", loading = false, icon, className, children, disabled, type = "button", ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn("inline-flex items-center justify-center whitespace-nowrap disabled:cursor-not-allowed disabled:hover:translate-y-0", VARIANTS[variant], SIZES[size], className)}
      {...rest}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}
