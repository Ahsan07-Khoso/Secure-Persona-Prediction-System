import type { AxiosResponse } from "axios";
import type { ListParams, Paginated } from "../types/api";
import type { Prediction, PredictionInput, ProtectedFile, Sensitivity } from "../types/models";
import { apiClient, blobErrorToApiError, cleanParams, saveBlobResponse, unwrap } from "./client";

export const predictionApi = {
  create: (input: PredictionInput) => unwrap<Prediction>(apiClient.post("/predictions/", input)),
  list: (params: ListParams) =>
    unwrap<Paginated<Prediction>>(apiClient.get("/predictions/", { params: cleanParams(params) })),
  get: (id: number) => unwrap<Prediction>(apiClient.get(`/predictions/${id}/`)),

  /** CSV export. The backend records this as a DATA_EXPORT activity and applies the bulk-export rule. */
  async exportCsv(params: ListParams) {
    try {
      const response: AxiosResponse<Blob> = await apiClient.get("/predictions/export/", {
        params: cleanParams(params),
        responseType: "blob",
      });
      saveBlobResponse(response, "predictions.csv");
    } catch (error) {
      throw await blobErrorToApiError(error);
    }
  },

  /** Recommendations for one prediction as a .txt file (recorded as a data export). */
  async downloadRecommendations(id: number) {
    try {
      const response: AxiosResponse<Blob> = await apiClient.get(`/predictions/${id}/recommendations-file/`, {
        responseType: "blob",
      });
      saveBlobResponse(response, `recommendations-${id}.txt`);
    } catch (error) {
      throw await blobErrorToApiError(error);
    }
  },

  /** Save the recommendations as an encrypted protected file, so they can be shared with colleagues. */
  saveRecommendations: (id: number, sensitivity: Sensitivity = "INTERNAL") =>
    unwrap<ProtectedFile>(apiClient.post(`/predictions/${id}/recommendations-file/`, { sensitivity })),
};
