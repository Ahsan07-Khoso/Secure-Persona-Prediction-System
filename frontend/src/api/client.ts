/**
 * Central Axios client.
 *
 * - The access token lives only in memory (never localStorage), so injected scripts can't read it
 *   from storage. The refresh token is an HttpOnly cookie the browser sends to /api/auth/ only.
 * - On a 401, the client refreshes once and retries. Concurrent 401s share one refresh request.
 * - Every error is converted to ApiError (see errors.ts).
 */
import axios, { type AxiosResponse, type InternalAxiosRequestConfig } from "axios";
import type { ApiSuccess, ListParams } from "../types/api";
import { toApiError } from "./errors";

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL || "/api";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 20000,
  headers: { "Content-Type": "application/json" },
});

let accessToken: string | null = null;
let refreshPromise: Promise<string> | null = null;
let sessionExpiredHandler: (() => void) | null = null;

export const tokenStore = {
  get: () => accessToken,
  set: (token: string | null) => {
    accessToken = token;
  },
};

export function onSessionExpired(handler: (() => void) | null) {
  sessionExpiredHandler = handler;
}

/**
 * Organisation policy answers (HTTP 403 with a known code) that the app handles globally:
 * MFA_SETUP_REQUIRED sends the user to Settings to turn on 2FA; ORGANIZATION_SUSPENDED signs them out.
 */
export type PolicyCode = "MFA_SETUP_REQUIRED" | "ORGANIZATION_SUSPENDED";
let policyHandler: ((code: PolicyCode) => void) | null = null;
export function onPolicyBlock(handler: ((code: PolicyCode) => void) | null) {
  policyHandler = handler;
}

// Endpoints used while signed out: a 401 from them is an answer (e.g. wrong 2FA code), not an expired session.
const NO_REFRESH_PATHS = [
  "/auth/login/", "/auth/register/", "/auth/token/refresh/", "/auth/logout/", "/auth/mfa/verify/",
  "/auth/verify-email/", "/auth/resend-verification/", "/auth/password-reset/",
];

/** Exchange the refresh cookie for a new access token. Shared by all concurrent callers. */
export function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = axios
      .post<ApiSuccess<{ access: string }>>(`${API_BASE_URL}/auth/token/refresh/`, {}, { withCredentials: true })
      .then((res) => {
        tokenStore.set(res.data.data.access);
        return res.data.data.access;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

apiClient.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error: unknown) => {
    const err = error as { config?: InternalAxiosRequestConfig & { _retry?: boolean }; response?: { status: number } };
    const original = err.config;
    const url = original?.url ?? "";
    if (err.response?.status === 401 && original && !original._retry && !NO_REFRESH_PATHS.some((p) => url.includes(p))) {
      original._retry = true;
      try {
        const token = await refreshAccessToken();
        original.headers.Authorization = `Bearer ${token}`;
        return apiClient(original);
      } catch {
        tokenStore.set(null);
        sessionExpiredHandler?.();
      }
    }
    const apiError = toApiError(error);
    if (apiError.status === 403 && (apiError.code === "MFA_SETUP_REQUIRED" || apiError.code === "ORGANIZATION_SUSPENDED")) {
      policyHandler?.(apiError.code);
    }
    throw apiError;
  },
);

/** Drop empty filter values so the URL stays clean and the backend never sees "undefined". */
export function cleanParams(params: ListParams = {}): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") out[key] = value;
  }
  return out;
}

/** Unwrap the {success, message, data} envelope. */
export async function unwrap<T>(request: Promise<AxiosResponse<ApiSuccess<T>>>): Promise<T> {
  const response = await request;
  return response.data.data;
}

/** Save a blob response (file download or CSV export) using the server-provided filename. */
export function saveBlobResponse(response: AxiosResponse<Blob>, fallbackName: string) {
  const header = String(response.headers["content-disposition"] ?? "");
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(header);
  const filename = match ? decodeURIComponent(match[1]) : fallbackName;
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/** Blob requests return JSON errors as blobs; parse them so the user sees the real message. */
export async function blobErrorToApiError(error: unknown) {
  const apiError = toApiError(error);
  const data = (error as { response?: { data?: unknown } }).response?.data;
  if (data instanceof Blob && data.type.includes("json")) {
    try {
      const body = JSON.parse(await data.text());
      return toApiError({ response: { status: apiError.status, data: body } });
    } catch {
      return apiError;
    }
  }
  return apiError;
}
