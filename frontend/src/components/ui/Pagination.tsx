import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./Button";
import { formatNumber } from "../../utils/format";

interface PaginationProps {
  page: number;
  totalPages: number;
  count: number;
  pageSize: number;
  onPageChange: (page: number) => void;
}

export function Pagination({ page, totalPages, count, pageSize, onPageChange }: PaginationProps) {
  if (count === 0) return null;
  const first = (page - 1) * pageSize + 1;
  const last = Math.min(page * pageSize, count);
  return (
    <nav aria-label="Pagination" className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm text-ink-muted">
      <p>
        Showing {formatNumber(first)}–{formatNumber(last)} of {formatNumber(count)}
      </p>
      <div className="flex items-center gap-2">
        <Button variant="secondary" size="sm" icon={<ChevronLeft className="h-4 w-4" aria-hidden />} disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
          Previous
        </Button>
        <span aria-current="page">Page {page} of {Math.max(totalPages, 1)}</span>
        <Button variant="secondary" size="sm" disabled={page >= totalPages} onClick={() => onPageChange(page + 1)}>
          Next <ChevronRight className="h-4 w-4" aria-hidden />
        </Button>
      </div>
    </nav>
  );
}
