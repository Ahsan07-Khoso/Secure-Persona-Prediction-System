import type { ReactElement } from "react";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthContextValue } from "../context/AuthContext";
import { AdminRoute, ProtectedRoute } from "../routes/guards";
import type { User } from "../types/models";

const baseUser: User = {
  id: 1, username: "ali", email: "ali@example.com", first_name: "Ali", last_name: "", phone: "", age: 30, gender: "MALE",
  role: "USER", is_active: true, is_locked: false, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z", last_login: null,
  email_verified: true, department: "", clearance: "INTERNAL", mfa_enabled: false, email_alerts: true,
  has_password: true, social_providers: [], organization: null, is_platform_admin: false,
};

function renderWithAuth(value: Partial<AuthContextValue>, element: ReactElement, path = "/private") {
  const auth: AuthContextValue = {
    status: "authenticated", user: baseUser, isAdmin: false,
    login: vi.fn(), logout: vi.fn(), setUser: vi.fn(), ...value,
  };
  return render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/login" element={<p>Login screen</p>} />
          <Route path={path} element={element} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe("route guards", () => {
  it("redirects anonymous users to the login page", () => {
    renderWithAuth({ status: "anonymous", user: null }, <ProtectedRoute><p>Secret</p></ProtectedRoute>);
    expect(screen.getByText("Login screen")).toBeInTheDocument();
    expect(screen.queryByText("Secret")).not.toBeInTheDocument();
  });

  it("shows a loading state while the session is being restored", () => {
    renderWithAuth({ status: "loading", user: null }, <ProtectedRoute><p>Secret</p></ProtectedRoute>);
    expect(screen.getByRole("status")).toHaveTextContent(/checking your session/i);
  });

  it("shows the forbidden page to non-admins on admin routes", () => {
    renderWithAuth({}, <AdminRoute><p>Admin tools</p></AdminRoute>);
    expect(screen.getByText(/don't have access/i)).toBeInTheDocument();
    expect(screen.queryByText("Admin tools")).not.toBeInTheDocument();
  });

  it("lets admins through", () => {
    renderWithAuth({ isAdmin: true, user: { ...baseUser, role: "ADMIN" } }, <AdminRoute><p>Admin tools</p></AdminRoute>);
    expect(screen.getByText("Admin tools")).toBeInTheDocument();
  });
});
