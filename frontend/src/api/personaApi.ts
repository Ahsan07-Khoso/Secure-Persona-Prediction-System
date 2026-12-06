import type { ActiveModelInfo, ComparisonReport, ModelVersion, PersonaLabel, PersonaReveal, Prediction } from "../types/models";
import { apiClient, unwrap } from "./client";

export const personaApi = {
  /** Labels and feature list of the active model version. */
  active: () => unwrap<ActiveModelInfo>(apiClient.get("/personas/labels/")),
  /** The current user's latest persona, or null if they have no prediction yet. */
  mine: () => unwrap<Prediction | null>(apiClient.get("/personas/me/")),
  models: () => unwrap<ModelVersion[]>(apiClient.get("/personas/models/")),
  activateModel: (id: number) => unwrap<ModelVersion>(apiClient.post(`/personas/models/${id}/activate/`)),
  updateLabel: (id: number, payload: Pick<PersonaLabel, "label" | "description" | "color">) =>
    unwrap<PersonaLabel>(apiClient.patch(`/personas/labels/${id}/`, payload)),
  /** Password-protected persona view: cluster number + the user's password (or 2FA code for social-only accounts). */
  reveal: (cluster_id: number, secret: { password?: string; code?: string }) =>
    unwrap<PersonaReveal>(apiClient.post("/personas/reveal/", { cluster_id, ...secret })),
  comparison: (id: number) => unwrap<ComparisonReport>(apiClient.get(`/personas/models/${id}/comparison/`)),
  runComparison: (id: number) =>
    unwrap<ComparisonReport>(apiClient.post(`/personas/models/${id}/comparison/`, null, { timeout: 120000 })),
  /** Plots need the auth header, so they are fetched as blobs and shown through object URLs. */
  async plotUrl(id: number, name: "elbow" | "silhouette" | "supervised_comparison" | "rf_confusion_matrix"): Promise<string> {
    const res = await apiClient.get<Blob>(`/personas/models/${id}/plots/${name}/`, { responseType: "blob" });
    return URL.createObjectURL(res.data);
  },
};
