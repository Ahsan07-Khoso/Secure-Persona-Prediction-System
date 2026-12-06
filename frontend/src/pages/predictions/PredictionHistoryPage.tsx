import { useState } from "react";
import { Download, FileText } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Button } from "../../components/ui/Button";
import { DataTable, type Column } from "../../components/ui/DataTable";
import { Pagination } from "../../components/ui/Pagination";
import { FilterBar, SearchInput } from "../../components/ui/FilterBar";
import { FilterInput, FilterSelect } from "../../components/ui/Field";
import { PersonaBadge, } from "../../components/domain/StatusBadges";
import { UserCell } from "../../components/domain/UserCell";
import { predictionApi } from "../../api/predictionApi";
import { personaApi } from "../../api/personaApi";
import { toApiError } from "../../api/errors";
import { usePaginatedList } from "../../hooks/usePaginatedList";
import { useAsync } from "../../hooks/useAsync";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { PAGE_SIZE } from "../../utils/constants";
import { formatDateTime, formatNumber, formatPercent } from "../../utils/format";
import type { Prediction } from "../../types/models";

export default function PredictionHistoryPage() {
  const { isAdmin, user } = useAuth();
  const [downloading, setDownloading] = useState<number | null>(null);

  const downloadRecommendations = async (p: Prediction) => {
    setDownloading(p.id);
    try {
      await predictionApi.downloadRecommendations(p.id);
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setDownloading(null);
    }
  };
  const toast = useToast();
  const labels = useAsync(() => personaApi.active(), []);
  const list = usePaginatedList(predictionApi.list, { search: "", persona: "", date_from: "", date_to: "", ordering: "-created_at" });
  const [exporting, setExporting] = useState(false);

  const onExport = async () => {
    setExporting(true);
    try {
      await predictionApi.exportCsv({ ...list.params, page: undefined, page_size: undefined });
      toast.success("Export downloaded. Exports are recorded in the activity log.");
    } catch (err) {
      toast.error(toApiError(err).message);
    } finally {
      setExporting(false);
    }
  };

  const columns: Column<Prediction>[] = [
    { key: "date", header: "Date", render: (p) => <span className="whitespace-nowrap">{formatDateTime(p.created_at)}</span> },
    ...(isAdmin ? [{ key: "user", header: "User", render: (p: Prediction) => <UserCell user={p.user} /> }] : []),
    {
      key: "input", header: "Input summary", hideBelow: "md",
      render: (p) => (
        <span className="text-ink-soft">
          Age {p.input.age} · income {formatNumber(p.input.income)} · spending {p.input.spending_score} · activity {p.input.activity_frequency}
        </span>
      ),
    },
    { key: "persona", header: "Persona", render: (p) => <PersonaBadge persona={p.persona} /> },
    { key: "certainty", header: "Certainty", className: "tabular-nums", render: (p) => formatPercent(p.confidence) },
    { key: "cluster", header: "Cluster", className: "tabular-nums", hideBelow: "md", render: (p) => `#${p.cluster_id}` },
    { key: "model", header: "Model version", hideBelow: "lg", render: (p) => <span className="text-ink-muted">{p.model_version}</span> },
    {
      key: "actions", header: "Recommendations", className: "text-right",
      render: (p) => (
        <Button variant="ghost" size="sm" loading={downloading === p.id} icon={<FileText className="h-4 w-4" aria-hidden />}
          aria-label={`Download recommendations for prediction ${p.id}`} title={p.user.id === user?.id ? "Download .txt" : "Download .txt (audited)"}
          onClick={() => downloadRecommendations(p)} />
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Prediction history"
        description={isAdmin ? "Every prediction made by every user." : "Predictions you have made."}
        actions={<Button variant="secondary" icon={<Download className="h-4 w-4" aria-hidden />} loading={exporting} onClick={onExport} disabled={list.count === 0}>Export CSV</Button>}
      />
      <Panel>
        <FilterBar onReset={list.resetFilters}>
          <SearchInput value={String(list.filters.search)} onChange={(v) => list.setFilter("search", v)} placeholder={isAdmin ? "Username or persona" : "Persona"} />
          <FilterSelect label="Persona" value={String(list.filters.persona)} onChange={(e) => list.setFilter("persona", e.target.value)}>
            <option value="">All personas</option>
            {labels.data?.labels.map((l) => <option key={l.key} value={l.key}>{l.label}</option>)}
          </FilterSelect>
          <FilterInput label="From" type="date" value={String(list.filters.date_from)} onChange={(e) => list.setFilter("date_from", e.target.value)} />
          <FilterInput label="To" type="date" value={String(list.filters.date_to)} onChange={(e) => list.setFilter("date_to", e.target.value)} />
        </FilterBar>
        <DataTable
          caption="Prediction history"
          columns={columns}
          rows={list.items}
          rowKey={(p) => p.id}
          loading={list.loading}
          error={list.error}
          onRetry={list.reload}
          emptyTitle="No predictions found"
          emptyHint="Try different filters, or make a prediction first."
        />
        <Pagination page={list.page} totalPages={list.totalPages} count={list.count} pageSize={PAGE_SIZE} onPageChange={list.setPage} />
      </Panel>
    </>
  );
}
