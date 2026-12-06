import type { ReactNode } from "react";
import { cn } from "../../utils/cn";

interface PanelProps {
  title?: string;
  description?: string;
  actions?: ReactNode;
  className?: string;
  bodyClassName?: string;
  children: ReactNode;
}

/** The prototype's `.card`: 20px radius, soft shadow, 22px padding, bold heading with muted subtitle. */
export function Panel({ title, description, actions, className, bodyClassName, children }: PanelProps) {
  return (
    <section className={cn("card animate-fade-up", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 px-[22px] pt-[22px]">
          <div>
            {title && <h3 className="text-lg font-bold">{title}</h3>}
            {description && <p className="mt-1.5 text-sm text-ink-muted">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn("p-[22px]", title || actions ? "pt-4" : "", bodyClassName)}>{children}</div>
    </section>
  );
}
