import type { ListParams, Paginated } from "../types/api";
import type { Clearance, Role, User } from "../types/models";
import { apiClient, cleanParams, unwrap } from "./client";

export const userApi = {
  list: (params: ListParams) => unwrap<Paginated<User>>(apiClient.get("/users/", { params: cleanParams(params) })),
  get: (id: number) => unwrap<User>(apiClient.get(`/users/${id}/`)),
  update: (id: number, payload: Partial<{ role: Role; is_active: boolean; department: string; clearance: Clearance }>) =>
    unwrap<User>(apiClient.patch(`/users/${id}/`, payload)),
  unlock: (id: number) => unwrap<User>(apiClient.post(`/users/${id}/unlock/`)),
  revokeSessions: (id: number) => unwrap<User>(apiClient.post(`/users/${id}/revoke-sessions/`)),
  resetMfa: (id: number) => unwrap<User>(apiClient.post(`/users/${id}/reset-mfa/`)),
};
