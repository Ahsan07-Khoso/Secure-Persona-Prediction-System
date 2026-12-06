import type { ApiErrorBody } from "../types/api";

/** Normalised error thrown by every API function. Components never see raw Axios errors. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: Record<string, string>;

  constructor(status: number, code: string, message: string, errors: ApiErrorBody["errors"] = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fieldErrors = Object.fromEntries(
      Object.entries(errors ?? {}).map(([field, value]) => [field, Array.isArray(value) ? value.join(" ") : String(value)]),
    );
  }
}

const FALLBACK_MESSAGES: Record<number, string> = {
  0: "Can't reach the server. Check your connection and try again.",
  401: "Your session has ended. Sign in again.",
  403: "You don't have permission to do that.",
  404: "That item doesn't exist or you can't access it.",
  413: "The file is larger than the upload limit.",
  429: "Too many requests. Wait a moment and try again.",
  500: "The server hit an error. Try again later.",
  503: "The service is temporarily unavailable.",
};

export const BACKEND_UNREACHABLE =
  "Can't reach the API server. Make sure the Django backend is running, then try again.";

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  const anyErr = error as { response?: { status: number; data?: unknown }; message?: string };
  if (anyErr && typeof anyErr === "object" && "response" in anyErr && anyErr.response) {
    const { status, data } = anyErr.response;
    const body = (data && typeof data === "object" ? data : {}) as Partial<ApiErrorBody>;
    // A 5xx without our JSON envelope did not come from Django: typically the dev proxy or Nginx
    // could not reach the backend at all (e.g. ECONNREFUSED). Say that instead of "server error".
    if (status >= 500 && !body.error_code) {
      return new ApiError(status, "BACKEND_UNREACHABLE", BACKEND_UNREACHABLE);
    }
    return new ApiError(
      status,
      body.error_code ?? `HTTP_${status}`,
      body.message ?? FALLBACK_MESSAGES[status] ?? FALLBACK_MESSAGES[500],
      body.errors,
    );
  }
  return new ApiError(0, "NETWORK_ERROR", FALLBACK_MESSAGES[0]);
}
