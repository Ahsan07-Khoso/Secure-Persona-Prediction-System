import type { ListParams, Paginated } from "../types/api";
import type { Alert, AlertStats } from "../types/models";
import { apiClient, cleanParams, unwrap } from "./client";

export const alertApi = {
  list: (params: ListParams) => unwrap<Paginated<Alert>>(apiClient.get("/alerts/", { params: cleanParams(params) })),
  get: (id: number) => unwrap<Alert>(apiClient.get(`/alerts/${id}/`)),
  stats: () => unwrap<AlertStats>(apiClient.get("/alerts/stats/")),
  acknowledge: (id: number) => unwrap<Alert>(apiClient.post(`/alerts/${id}/acknowledge/`)),
  resolve: (id: number, resolution_note: string) =>
    unwrap<Alert>(apiClient.post(`/alerts/${id}/resolve/`, { resolution_note })),
};
