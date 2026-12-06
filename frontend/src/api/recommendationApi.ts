import type { Recommendation } from "../types/models";
import { apiClient, unwrap } from "./client";

export const recommendationApi = {
  /** Recommendations for the current user's latest persona. */
  mine: () => unwrap<Recommendation[]>(apiClient.get("/recommendations/")),
};
