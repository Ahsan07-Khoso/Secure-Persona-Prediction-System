import { useCallback, useState } from "react";
import type { ListParams, Paginated } from "../types/api";
import { PAGE_SIZE } from "../utils/constants";
import { useAsync } from "./useAsync";
import { useDebounce } from "./useDebounce";

/**
 * Filters + page state for server-side paginated lists. Changing a filter returns to page 1.
 * The `search` filter is debounced so typing doesn't send a request per keystroke.
 */
export function usePaginatedList<T, F extends ListParams>(fetcher: (params: ListParams) => Promise<Paginated<T>>, initialFilters: F) {
  const [filters, setFilters] = useState<F>(initialFilters);
  const [page, setPage] = useState(1);
  const debouncedSearch = useDebounce(filters.search ?? "");

  const params: ListParams = { ...filters, search: debouncedSearch, page, page_size: PAGE_SIZE };
  const key = JSON.stringify(params);
  const state = useAsync(() => fetcher(params), [key]);

  const setFilter = useCallback(<K extends keyof F>(name: K, value: F[K]) => {
    setFilters((prev) => ({ ...prev, [name]: value }));
    setPage(1);
  }, []);

  const resetFilters = useCallback(() => {
    setFilters(initialFilters);
    setPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
    items: state.data?.results ?? [],
    count: state.data?.count ?? 0,
    totalPages: state.data?.total_pages ?? 1,
    page,
    setPage,
    filters,
    setFilter,
    resetFilters,
    params,
    loading: state.loading,
    error: state.error,
    reload: state.reload,
    replaceItem: (predicate: (item: T) => boolean, next: T) =>
      state.data && state.setData({ ...state.data, results: state.data.results.map((i) => (predicate(i) ? next : i)) }),
  };
}
