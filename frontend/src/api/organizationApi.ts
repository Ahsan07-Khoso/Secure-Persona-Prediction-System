import type { ListParams, Paginated } from "../types/api";
import type {
  Invitation, InviteLookup, Organization, OrganizationBrand, OrganizationUpdate, PlatformSummary, Role, User,
} from "../types/models";
import { apiClient, cleanParams, unwrap } from "./client";

export interface CompanySignupPayload {
  organization_name: string;
  first_name: string;
  last_name: string;
  username: string;
  email: string;
  phone?: string;
  age: number;
  gender: string;
  password: string;
  confirm_password: string;
}

export const organizationApi = {
  /** Register a new company and its first administrator. */
  signup: (payload: CompanySignupPayload) =>
    apiClient.post("/organizations/signup/", payload)
      .then((r) => r.data as { message: string; data: { organization: OrganizationBrand; user: User } }),
  /** Company name/branding for an invite link or code (public). */
  lookup: (invite: string) => unwrap<InviteLookup>(apiClient.get("/organizations/lookup/", { params: { invite } })),
  /** Members get the brand; administrators get every setting. */
  current: () => unwrap<Organization | OrganizationBrand>(apiClient.get("/organizations/current/")),
  update: (payload: OrganizationUpdate) => unwrap<Organization>(apiClient.patch("/organizations/current/", payload)),
  rotateInviteCode: () => unwrap<Organization>(apiClient.post("/organizations/current/invite-code/")),
  invitations: () => unwrap<Invitation[]>(apiClient.get("/organizations/current/invitations/")),
  invite: (email: string, role: Role) =>
    unwrap<Invitation>(apiClient.post("/organizations/current/invitations/", { email, role })),
  cancelInvitation: (id: number) => unwrap<Invitation>(apiClient.delete(`/organizations/current/invitations/${id}/`)),

  // Platform operators
  platformList: (params: ListParams) =>
    unwrap<Paginated<Organization>>(apiClient.get("/organizations/platform/", { params: cleanParams(params) })),
  platformUpdate: (id: number, payload: Partial<Pick<Organization, "status" | "plan" | "max_users">>) =>
    unwrap<Organization>(apiClient.patch(`/organizations/platform/${id}/`, payload)),
  platformSummary: () => unwrap<PlatformSummary>(apiClient.get("/organizations/platform-summary/")),
};
