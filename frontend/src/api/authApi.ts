import type { MfaSetup, SocialProvider, User, UserSession } from "../types/models";
import { API_BASE_URL, apiClient, tokenStore, unwrap, refreshAccessToken } from "./client";

export interface RegisterPayload {
  first_name: string;
  last_name: string;
  username: string;
  email: string;
  phone: string;
  age: number;
  gender: string;
  password: string;
  confirm_password: string;
  /** Company invite code, or the token from a personal invitation link. */
  invite?: string;
}

export interface ProfilePayload {
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
  age: number | null;
  gender: string;
}

/** Sign-in either finishes, or (accounts with 2FA) asks for a code with a short-lived ticket. */
export type LoginOutcome = { kind: "signed_in"; user: User } | { kind: "mfa_required"; ticket: string };

interface LoginResponse { access?: string; user?: User; mfa_required?: boolean; mfa_ticket?: string }

function finish(data: LoginResponse): LoginOutcome {
  if (data.mfa_required && data.mfa_ticket) return { kind: "mfa_required", ticket: data.mfa_ticket };
  tokenStore.set(data.access ?? null);
  return { kind: "signed_in", user: data.user as User };
}

export const authApi = {
  /** Creates the account and sends a verification email. The user signs in after verifying. */
  register: (payload: RegisterPayload) => apiClient.post("/auth/register/", payload).then((r) => r.data as { message: string; data: User }),

  async login(identifier: string, password: string): Promise<LoginOutcome> {
    return finish(await unwrap<LoginResponse>(apiClient.post("/auth/login/", { identifier, password })));
  },

  async verifyMfa(ticket: string, code: string): Promise<User> {
    const outcome = finish(await unwrap<LoginResponse>(apiClient.post("/auth/mfa/verify/", { ticket, code })));
    if (outcome.kind !== "signed_in") throw new Error("Unexpected second 2FA challenge.");
    return outcome.user;
  },

  async logout(): Promise<void> {
    try {
      await apiClient.post("/auth/logout/");
    } finally {
      tokenStore.set(null);
    }
  },

  /** Restore a session from the refresh cookie. Throws if there is no valid session. */
  restoreSession: () => refreshAccessToken(),

  me: () => unwrap<User>(apiClient.get("/auth/me/")),
  updateProfile: (payload: ProfilePayload) =>
    apiClient.patch("/auth/profile/", payload).then((r) => r.data as { message: string; data: User }),
  /** Other sessions are revoked server-side; this session gets a fresh access token. */
  async changePassword(payload: { old_password: string; new_password: string; confirm_password: string }): Promise<void> {
    const data = await unwrap<{ access: string }>(apiClient.put("/auth/change-password/", payload));
    tokenStore.set(data.access);
  },
  updatePreferences: (payload: { email_alerts: boolean }) => unwrap<User>(apiClient.patch("/auth/preferences/", payload)),

  // ---------------------------------------------------------------- email links
  verifyEmail: (token: string) =>
    apiClient.post("/auth/verify-email/", { token }).then((r) => r.data as { message: string; data: User }),
  resendVerification: (email: string) =>
    apiClient.post("/auth/resend-verification/", { email }).then((r) => (r.data as { message: string }).message),
  requestPasswordReset: (email: string) =>
    apiClient.post("/auth/password-reset/", { email }).then((r) => (r.data as { message: string }).message),
  confirmPasswordReset: (payload: { uid: string; token: string; new_password: string; confirm_password: string }) =>
    apiClient.post("/auth/password-reset/confirm/", payload).then((r) => (r.data as { message: string }).message),

  // ---------------------------------------------------------------- two-factor
  mfaSetup: () => unwrap<MfaSetup>(apiClient.post("/auth/mfa/setup/")),
  mfaEnable: (code: string) => unwrap<{ recovery_codes: string[] }>(apiClient.post("/auth/mfa/enable/", { code })),
  mfaDisable: (payload: { password: string; code: string }) => unwrap<User>(apiClient.post("/auth/mfa/disable/", payload)),

  // ---------------------------------------------------------------- sessions
  sessions: () => unwrap<UserSession[]>(apiClient.get("/auth/sessions/")),
  revokeSession: (id: number) => apiClient.delete(`/auth/sessions/${id}/`),
  revokeOtherSessions: () => apiClient.post("/auth/sessions/"),

  // ---------------------------------------------------------------- social sign-in
  socialProviders: () => unwrap<SocialProvider[]>(apiClient.get("/auth/social/providers/")),
  /** Full-page navigation: the provider's sign-in page can't be shown inside an XHR. */
  socialStartUrl: (provider: string, next = "/dashboard") =>
    `${API_BASE_URL}/auth/social/${encodeURIComponent(provider)}/start/?next=${encodeURIComponent(next)}`,
};
