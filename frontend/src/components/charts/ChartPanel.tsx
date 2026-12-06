import type { ReactNode } from "react";
import { Panel } from "../ui/Panel";

/** Fixed-height chart frame with an empty state, so the grid doesn't jump while loading. */
export function ChartPanel({ title, description, empty, children, className }: { title: string; description?: string; empty: boolean; children: ReactNode; className?: string }) {
  return (
    <Panel title={title} description={description} className={className}>
      <div className="h-[300px]">
        {empty ? (
          <div className="flex h-full items-center justify-center text-sm text-ink-muted">No data for this period yet.</div>
        ) : (
          children
        )}
      </div>
    </Panel>
  );
}
