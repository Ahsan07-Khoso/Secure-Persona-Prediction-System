import { describe, expect, it } from "vitest";
import { formatBytes, formatPercent, formatRelative, fullName, humanize } from "../utils/format";

describe("formatters", () => {
  it("humanizes enum values for display", () => {
    expect(humanize("HIGHLY_CONFIDENTIAL")).toBe("Highly confidential");
    expect(humanize(null)).toBe("—");
  });
  it("formats byte sizes", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(10 * 1024 * 1024)).toBe("10 MB");
  });
  it("formats certainty as a whole percentage", () => {
    expect(formatPercent(0.614)).toBe("61%");
  });
  it("formats relative times", () => {
    const now = new Date("2026-09-26T12:00:00Z");
    expect(formatRelative("2026-09-26T11:59:30Z", now)).toBe("just now");
    expect(formatRelative("2026-09-26T11:15:00Z", now)).toBe("45 min ago");
    expect(formatRelative("2026-09-26T07:00:00Z", now)).toBe("5 h ago");
  });
  it("falls back to username when names are empty", () => {
    expect(fullName({ first_name: "", last_name: "", username: "ali" })).toBe("ali");
    expect(fullName({ first_name: "Ali", last_name: "Khan", username: "ali" })).toBe("Ali Khan");
  });
});
