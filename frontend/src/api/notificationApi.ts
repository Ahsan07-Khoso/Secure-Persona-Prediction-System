import type { ListParams, Paginated } from "../types/api";
import type { EmailLogEntry } from "../types/models";
import { apiClient, cleanParams, unwrap } from "./client";

export const notificationApi = {
  emails: (params: ListParams) =>
    unwrap<Paginated<EmailLogEntry>>(apiClient.get("/notifications/emails/", { params: cleanParams(params) })),
};
