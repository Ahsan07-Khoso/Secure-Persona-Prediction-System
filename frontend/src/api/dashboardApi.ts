import type { ActivityLog, Alert, DashboardCharts, DashboardSummary } from "../types/models";
import { apiClient, unwrap } from "./client";

export const dashboardApi = {
  summary: () => unwrap<DashboardSummary>(apiClient.get("/dashboard/summary/")),
  charts: (days: number) => unwrap<DashboardCharts>(apiClient.get("/dashboard/charts/", { params: { days } })),
  recentActivity: () => unwrap<ActivityLog[]>(apiClient.get("/dashboard/recent-activity/")),
  recentAlerts: () => unwrap<Alert[]>(apiClient.get("/dashboard/recent-alerts/")),
};
