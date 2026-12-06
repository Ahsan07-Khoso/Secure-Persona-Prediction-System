import { apiClient, unwrap } from "./client";

export interface HealthData {
  service: string;
  database: "up" | "down";
}

export const getHealth = () => unwrap<HealthData>(apiClient.get("/health/"));
