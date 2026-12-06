import type { ChatReply } from "../types/models";
import { apiClient, unwrap } from "./client";

export const assistantApi = {
  ask: (message: string) => unwrap<ChatReply>(apiClient.post("/assistant/chat/", { message })),
};
