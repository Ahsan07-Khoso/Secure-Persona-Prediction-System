import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { cn } from "../utils/cn";

/** Prototype login screen: full-screen blue gradient with a centered white card. */
export function AuthLayout({ title, subtitle, children, wide = false }: { title: string; subtitle: string; children: ReactNode; wide?: boolean }) {
  return (
    <div className="gradient-login flex min-h-screen flex-col items-center justify-center px-4 py-10">
      <div className={cn("w-full animate-pop-in", wide ? "max-w-[560px]" : "max-w-[420px]")}>
        <Link to="/" className="mb-4 inline-flex items-center gap-1.5 text-sm font-semibold text-blue-100 hover:text-white">
          <ArrowLeft className="h-4 w-4" aria-hidden /> Back to home
        </Link>
        <div className="rounded-login bg-surface/95 p-6 shadow-login sm:p-8">
          <h1 className="text-[30px] font-bold leading-tight">{title}</h1>
          <p className="mb-6 mt-2.5 text-ink-muted">{subtitle}</p>
          {children}
        </div>
      </div>
    </div>
  );
}
