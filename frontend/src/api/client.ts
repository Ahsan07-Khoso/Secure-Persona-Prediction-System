
/**
 * Central Axios client.
 *
 * - Access token is stored only in memory.
 * - Refresh token is stored in an HttpOnly cookie.
 * - Concurrent refresh requests share one promise.
 * - API requests have a configured timeout.
 * - Compatible with Vercel frontend and Render backend.
 */

import axios, {
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from "axios";

import type { ApiSuccess, ListParams } from "../types/api";
import { toApiError } from "./errors";

// Production and development API configuration.
export const API_BASE_URL: string = (
  import.meta.env.VITE_API_BASE_URL || "/api"
).replace(/\/+$/, "");

// Prevent indefinitely pending API requests.
const API_TIMEOUT = 20000;

// Central Axios instance.
export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: API_TIMEOUT,
  headers: {
    "Content-Type": "application/json",
  },
});

// In-memory authentication state.
let accessToken: string | null = null;
let refreshPromise: Promise<string> | null = null;
let sessionExpiredHandler: (() => void) | null = null;

// Secure access token store.
export const tokenStore = {
  get: () => accessToken,

  set: (token: string | null) => {
    accessToken = token;
  },
};

// Register session expiration handler.
export function onSessionExpired(
  handler: (() => void) | null
) {
  sessionExpiredHandler = handler;
}

/**
 * Organization security policy handlers.
 */

export type PolicyCode =
  | "MFA_SETUP_REQUIRED"
  | "ORGANIZATION_SUSPENDED";

let policyHandler: ((code: PolicyCode) => void) | null = null;

export function onPolicyBlock(
  handler: ((code: PolicyCode) => void) | null
) {
  policyHandler = handler;
}

/**
 * Public authentication endpoints.
 * These endpoints must not trigger automatic token refresh
 * when they return HTTP 401.
 */

const NO_REFRESH_PATHS = [
  "/auth/login/",
  "/auth/register/",
  "/auth/token/refresh/",
  "/auth/logout/",
  "/auth/mfa/verify/",
  "/auth/verify-email/",
  "/auth/resend-verification/",
  "/auth/password-reset/",
];

/**
 * Exchange refresh cookie for a new access token.
 * Concurrent callers share the same refresh request.
 */

export function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = axios
      .post<ApiSuccess<{ access: string }>>(
        `${API_BASE_URL}/auth/token/refresh/`,
        {},
        {
          withCredentials: true,
          timeout: API_TIMEOUT,
          headers: {
            "Content-Type": "application/json",
          },
        }
      )
      .then((response) => {
        const token = response.data?.data?.access;

        // Prevent malformed API responses from breaking authentication.
        if (!token || typeof token !== "string") {
          throw new Error("Invalid session response");
        }

        tokenStore.set(token);

        return token;
      })
      .catch((error) => {
        // Clear invalid or expired authentication state.
        tokenStore.set(null);

        throw error;
      })
      .finally(() => {
        // Allow future refresh attempts.
        refreshPromise = null;
      });
  }

  return refreshPromise;
}

/**
 * Request interceptor.
 * Attach JWT access token when available.
 */

apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    if (accessToken) {
      config.headers.Authorization = `Bearer ${accessToken}`;
    }

    return config;
  }
);

/**
 * Response interceptor.
 * Handle expired tokens and security policies.
 */

apiClient.interceptors.response.use(
  (response: AxiosResponse) => response,

  async (error: unknown) => {
    const err = error as {
      config?: InternalAxiosRequestConfig & {
        _retry?: boolean;
      };
      response?: {
        status: number;
      };
    };

    const original = err.config;
    const url = original?.url ?? "";

    // Refresh expired access token only once.
    if (
      err.response?.status === 401 &&
      original &&
      !original._retry &&
      !NO_REFRESH_PATHS.some((path) => url.includes(path))
    ) {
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

    // Convert Axios errors to project-specific API errors.
    const apiError = toApiError(error);

    // Handle organization security policies.
    if (
      apiError.status === 403 &&
      (
        apiError.code === "MFA_SETUP_REQUIRED" ||
        apiError.code === "ORGANIZATION_SUSPENDED"
      )
    ) {
      policyHandler?.(apiError.code);
    }

    throw apiError;
  }
);

/**
 * Remove empty filter parameters.
 */

export function cleanParams(
  params: ListParams = {}
): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};

  for (const [key, value] of Object.entries(params)) {
    if (
      value !== undefined &&
      value !== null &&
      value !== ""
    ) {
      out[key] = value;
    }
  }

  return out;
}

/**
 * Unwrap the standard API response envelope.
 */

export async function unwrap<T>(
  request: Promise<AxiosResponse<ApiSuccess<T>>>
): Promise<T> {
  const response = await request;

  return response.data.data;
}

/**
 * Download protected files and CSV exports.
 */

export function saveBlobResponse(
  response: AxiosResponse<Blob>,
  fallbackName: string
) {
  const header = String(
    response.headers["content-disposition"] ?? ""
  );

  const match =
    /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(header);

  const filename = match
    ? decodeURIComponent(match[1])
    : fallbackName;

  const url = URL.createObjectURL(response.data);

  const link = document.createElement("a");

  link.href = url;
  link.download = filename;

  document.body.appendChild(link);

  link.click();
  link.remove();

  URL.revokeObjectURL(url);
}

/**
 * Convert JSON errors returned as blobs
 * into readable project API errors.
 */

export async function blobErrorToApiError(
  error: unknown
) {
  const apiError = toApiError(error);

  const data = (
    error as {
      response?: {
        data?: unknown;
      };
    }
  ).response?.data;

  if (
    data instanceof Blob &&
    data.type.includes("json")
  ) {
    try {
      const body = JSON.parse(await data.text());

      return toApiError({
        response: {
          status: apiError.status,
          data: body,
        },
      });
    } catch {
      return apiError;
    }
  }

  return apiError;
}
