import type { ListParams, Paginated } from "../types/api";
import type { BehaviorProfile, DetectionRule, EventStatus, RankedRisk, RiskResult, SecurityEvent } from "../types/models";
import { apiClient, blobErrorToApiError, cleanParams, saveBlobResponse, unwrap } from "./client";

export type RuleUpdate = Pick<DetectionRule, "threshold" | "window_minutes" | "cooldown_minutes" | "severity" | "is_enabled">;

export const securityApi = {
  events: (params: ListParams) =>
    unwrap<Paginated<SecurityEvent>>(apiClient.get("/security/events/", { params: cleanParams(params) })),
  updateEventStatus: (id: number, status: EventStatus) =>
    unwrap<SecurityEvent>(apiClient.patch(`/security/events/${id}/`, { status })),
  rules: () => unwrap<DetectionRule[]>(apiClient.get("/security/rules/")),
  updateRule: (id: number, payload: RuleUpdate) =>
    unwrap<DetectionRule>(apiClient.patch(`/security/rules/${id}/`, payload)),
  myBehavior: () => unwrap<BehaviorProfile>(apiClient.get("/security/behavior/me/")),
  userBehavior: (userId: number) => unwrap<BehaviorProfile>(apiClient.get(`/security/behavior/${userId}/`)),
  myRisk: () => unwrap<RiskResult>(apiClient.get("/security/risk/me/")),
  riskRanking: (limit = 20) => unwrap<RankedRisk[]>(apiClient.get("/security/risk/", { params: { limit } })),
  async downloadReport(days: number, format: "pdf" | "csv") {
    try {
      const res = await apiClient.get<Blob>("/security/report/", { params: { days, format }, responseType: "blob" });
      saveBlobResponse(res, `security-report.${format}`);
    } catch (err) {
      throw await blobErrorToApiError(err);
    }
  },
};
