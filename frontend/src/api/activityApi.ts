import type { ListParams, Paginated } from "../types/api";
import type { ActivityLog } from "../types/models";
import { apiClient, cleanParams, unwrap } from "./client";

export const activityApi = {
  list: (params: ListParams) =>
    unwrap<Paginated<ActivityLog>>(apiClient.get("/activities/", { params: cleanParams(params) })),
  get: (id: number) => unwrap<ActivityLog>(apiClient.get(`/activities/${id}/`)),
};
