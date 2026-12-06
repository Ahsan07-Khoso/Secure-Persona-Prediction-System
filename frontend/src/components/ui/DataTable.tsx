import type { ReactNode } from "react";
import type { ApiError } from "../../api/errors";
import { cn } from "../../utils/cn";
import { EmptyState, ErrorState, LoadingState } from "./StateViews";

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  className?: string;
  /** Hide on narrow screens to keep tables readable on tablets/phones. */
  hideBelow?: "md" | "lg" | "xl";
}

const HIDE: Record<NonNullable<Column<unknown>["hideBelow"]>, string> = {
  md: "hidden md:table-cell",
  lg: "hidden lg:table-cell",
  xl: "hidden xl:table-cell",
};

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string | number;
  loading?: boolean;
  error?: ApiError | null;
  onRetry?: () => void;
  emptyTitle: string;
  emptyHint?: string;
  onRowClick?: (row: T) => void;
  rowClassName?: (row: T) => string | undefined;
  caption?: string;
}

export function DataTable<T>({
  columns, rows, rowKey, loading, error, onRetry, emptyTitle, emptyHint, onRowClick, rowClassName, caption,
}: DataTableProps<T>) {
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  if (loading && rows.length === 0) return <LoadingState />;
  if (!loading && rows.length === 0) return <EmptyState title={emptyTitle} hint={emptyHint} />;

  return (
    <div className={cn("-mx-[22px] overflow-x-auto", loading && "opacity-60 transition-opacity")} aria-busy={loading || undefined}>
      <table className="w-full min-w-[640px] border-collapse text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr className="border-b border-line bg-subtle text-left text-sm font-bold text-ink-soft">
            {columns.map((c) => (
              <th key={c.key} scope="col" className={cn("px-[22px] py-3.5 font-bold", c.hideBelow && HIDE[c.hideBelow], c.className)}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              onKeyDown={onRowClick ? (e) => { if (e.key === "Enter") onRowClick(row); } : undefined}
              tabIndex={onRowClick ? 0 : undefined}
              className={cn(
                "border-b border-line transition-colors last:border-0 hover:bg-hover",
                onRowClick && "cursor-pointer focus:bg-hover focus:outline-none",
                rowClassName?.(row),
              )}
            >
              {columns.map((c) => (
                <td key={c.key} className={cn("px-[22px] py-3.5 align-top text-ink", c.hideBelow && HIDE[c.hideBelow], c.className)}>
                  {c.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
