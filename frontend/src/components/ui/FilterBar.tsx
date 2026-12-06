import type { ReactNode } from "react";
import { Search } from "lucide-react";
import { Button } from "./Button";

export function FilterBar({ children, onReset }: { children: ReactNode; onReset?: () => void }) {
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3">
      {children}
      {onReset && <Button variant="ghost" size="sm" className="mb-0.5" onClick={onReset}>Clear filters</Button>}
    </div>
  );
}

export function SearchInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <label className="relative flex min-w-[14rem] flex-1 flex-col gap-1 text-xs font-semibold text-ink-muted sm:max-w-xs">
      Search
      <span className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" aria-hidden />
        <input
          type="search"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="block h-10 w-full rounded-xl border border-line bg-subtle pl-9 pr-3 text-sm text-ink placeholder:text-ink-muted/80 focus:border-brand-bright focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
      </span>
    </label>
  );
}
