import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import LoginPage from "../pages/auth/LoginPage";
import { AuthContext, type AuthContextValue } from "../context/AuthContext";
import { ToastProvider } from "../context/ToastContext";
import { ApiError } from "../api/errors";

// The social buttons ask the server which providers are configured; none in tests.
vi.mock("../api/authApi", async (importOriginal) => {
  const real = await importOriginal<typeof import("../api/authApi")>();
  return { ...real, authApi: { ...real.authApi, socialProviders: vi.fn().mockResolvedValue([]) } };
});

function TwoFactorProbe() {
  const location = useLocation();
  const state = location.state as { ticket?: string };
  return <p>2FA step, ticket {state?.ticket}</p>;
}

function renderLogin(login: AuthContextValue["login"]) {
  const auth: AuthContextValue = { status: "anonymous", user: null, isAdmin: false, login, logout: vi.fn(), setUser: vi.fn() };
  return render(
    <ToastProvider>
      <AuthContext.Provider value={auth}>
        <MemoryRouter initialEntries={["/login"]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/login/2fa" element={<TwoFactorProbe />} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </ToastProvider>,
  );
}

function fillAndSubmit(identifier: string, password: string) {
  fireEvent.change(screen.getByLabelText("Username or email"), { target: { value: identifier } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: password } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("LoginPage", () => {
  it("validates empty fields without calling the API", () => {
    const login = vi.fn();
    renderLogin(login);
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(screen.getByText("Enter username or email.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it("explains a locked account and clears the password", async () => {
    const login = vi.fn().mockRejectedValue(new ApiError(403, "ACCOUNT_LOCKED", "Locked"));
    renderLogin(login);
    fillAndSubmit("ali", "wrong-password");
    expect(await screen.findByText(/temporarily locked/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveValue("");
  });

  it("offers to resend the verification email for an unverified account", async () => {
    const login = vi.fn().mockRejectedValue(new ApiError(403, "EMAIL_NOT_VERIFIED", "Verify your email first."));
    renderLogin(login);
    fillAndSubmit("ali@example.com", "Correct-Horse-9");
    expect(await screen.findByRole("button", { name: /resend/i })).toBeInTheDocument();
  });

  it("moves to the two-factor step when the account has 2FA", async () => {
    const login = vi.fn().mockResolvedValue({ kind: "mfa_required", ticket: "T-123" });
    renderLogin(login);
    fillAndSubmit("ali", "Correct-Horse-9");
    expect(await screen.findByText("2FA step, ticket T-123")).toBeInTheDocument();
  });
});
