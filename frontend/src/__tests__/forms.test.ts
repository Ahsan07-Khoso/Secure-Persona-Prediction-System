import { describe, expect, it } from "vitest";
import { validateRegistration } from "../pages/auth/RegisterPage";
import { loginErrorMessage } from "../pages/auth/LoginPage";
import { validatePrediction } from "../pages/predictions/PredictPage";
import { hasErrors } from "../utils/validation";

const validRegistration = {
  first_name: "Fatima", last_name: "Shaikh", username: "fatima_s", email: "fatima@example.com", phone: "+92 300 1234567",
  age: "22", gender: "FEMALE", password: "Secure!Pass2026", confirm_password: "Secure!Pass2026",
};

describe("registration validation", () => {
  it("accepts a complete, valid form", () => {
    expect(hasErrors(validateRegistration(validRegistration))).toBe(false);
  });
  it("flags mismatched passwords, bad email and invalid username", () => {
    const e = validateRegistration({ ...validRegistration, email: "not-an-email", username: "a b", confirm_password: "other" });
    expect(e.email).toBeTruthy();
    expect(e.username).toBeTruthy();
    expect(e.confirm_password).toBe("The passwords don't match.");
  });
  it("phone is optional", () => {
    expect(validateRegistration({ ...validRegistration, phone: "" }).phone).toBeUndefined();
  });
});

describe("prediction validation", () => {
  const valid = { age: "32", gender: "FEMALE", income: "65000", spending_score: "72", activity_frequency: "14" };
  it("accepts values inside the training ranges", () => {
    expect(hasErrors(validatePrediction(valid))).toBe(false);
  });
  it("rejects ages outside 18–100 and scores outside 1–100", () => {
    const e = validatePrediction({ ...valid, age: "15", spending_score: "150" });
    expect(e.age).toBeTruthy();
    expect(e.spending_score).toBeTruthy();
  });
  it("requires gender even though the model ignores it (it is stored)", () => {
    expect(validatePrediction({ ...valid, gender: "" }).gender).toBeTruthy();
  });
});

describe("login error messages", () => {
  it("explains a locked account", () => {
    expect(loginErrorMessage("ACCOUNT_LOCKED", "x")).toMatch(/temporarily locked/);
  });
  it("falls back to the server message for unknown codes", () => {
    expect(loginErrorMessage("SOMETHING_ELSE", "Server said no")).toBe("Server said no");
  });
});
