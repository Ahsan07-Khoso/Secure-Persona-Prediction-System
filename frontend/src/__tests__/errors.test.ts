import { describe, expect, it } from "vitest";
import { ApiError, toApiError } from "../api/errors";

describe("toApiError", () => {
  it("reads the backend error envelope", () => {
    const err = toApiError({
      response: { status: 400, data: { success: false, message: "Validation failed", error_code: "VALIDATION_ERROR", errors: { email: ["Already registered."] } } },
    });
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(400);
    expect(err.code).toBe("VALIDATION_ERROR");
    expect(err.fieldErrors.email).toBe("Already registered.");
  });
  it("uses a readable fallback when the body is not JSON", () => {
    const err = toApiError({ response: { status: 429, data: "<html>" } });
    expect(err.code).toBe("HTTP_429");
    expect(err.message).toMatch(/Too many requests/);
  });
  it("explains an unreachable backend (proxy 5xx without the API envelope)", () => {
    const err = toApiError({ response: { status: 500, data: "" } });
    expect(err.code).toBe("BACKEND_UNREACHABLE");
    expect(err.message).toMatch(/Django backend is running/);
  });
  it("keeps real server errors that use the API envelope", () => {
    const err = toApiError({ response: { status: 500, data: { success: false, message: "Server error", error_code: "SERVER_ERROR" } } });
    expect(err.code).toBe("SERVER_ERROR");
  });
  it("treats a missing response as a network error", () => {
    const err = toApiError(new Error("Network Error"));
    expect(err.status).toBe(0);
    expect(err.code).toBe("NETWORK_ERROR");
  });
  it("passes ApiError through unchanged", () => {
    const original = new ApiError(403, "POLICY_BLOCKED", "Blocked");
    expect(toApiError(original)).toBe(original);
  });
});
