import { describe, expect, it } from "vitest";
import { numberInRange, passwordStrength, required } from "../utils/validation";

describe("passwordStrength", () => {
  it("rejects short passwords regardless of variety", () => {
    const r = passwordStrength("Ab1!");
    expect(r.acceptable).toBe(false);
    expect(r.score).toBeLessThanOrEqual(1);
  });
  it("rejects all-numeric passwords (mirrors Django's NumericPasswordValidator)", () => {
    expect(passwordStrength("1234567890").acceptable).toBe(false);
  });
  it("accepts a long password with mixed case, digits and symbols", () => {
    const r = passwordStrength("Secure!Pass2026");
    expect(r.acceptable).toBe(true);
    expect(r.label).toBe("Strong");
  });
  it("reports each individual check", () => {
    const ids = passwordStrength("abcdefgh").checks.filter((c) => !c.passed).map((c) => c.id);
    expect(ids).toEqual(["case", "digit", "symbol"]);
  });
});

describe("field validators", () => {
  it("required trims whitespace", () => {
    expect(required("   ", "Username")).toBe("Enter username.");
    expect(required("ali", "Username")).toBeUndefined();
  });
  it("numberInRange enforces bounds and integers", () => {
    expect(numberInRange("", "Age", 18, 100)).toBe("Enter age.");
    expect(numberInRange("abc", "Age", 18, 100)).toBe("Age must be a number.");
    expect(numberInRange("17", "Age", 18, 100)).toBe("Age must be between 18 and 100.");
    expect(numberInRange("20.5", "Age", 18, 100, true)).toBe("Age must be a whole number.");
    expect(numberInRange("42", "Age", 18, 100, true)).toBeUndefined();
  });
});
