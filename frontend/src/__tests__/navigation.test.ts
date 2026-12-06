import { describe, expect, it } from "vitest";
import { navFor, USER_NAV } from "../layouts/navigation";
import type { User } from "../types/models";

const base = {
  id: 1, username: "u", email: "u@x.test", first_name: "", last_name: "", phone: "", age: 30, gender: "", role: "USER",
  is_active: true, is_locked: false, created_at: "", updated_at: "", last_login: null, email_verified: true, department: "",
  clearance: "INTERNAL", mfa_enabled: false, email_alerts: true, has_password: true, social_providers: [],
  organization: null, is_platform_admin: false,
} as User;
const org = { id: 7, name: "Acme", slug: "acme", primary_color: "#2563EB", require_mfa: false };
const paths = (u: User) => navFor(u).map((i) => i.to);

describe("navFor", () => {
  it("gives users the user menu, including the protected persona and shared files", () => {
    expect(navFor(base)).toBe(USER_NAV);
    expect(paths(base)).toEqual(expect.arrayContaining(["/persona", "/shared"]));
  });

  it("adds Organization for a company's administrators, but not Platform", () => {
    const p = paths({ ...base, role: "ADMIN", organization: org });
    expect(p).toContain("/admin/organization");
    expect(p).not.toContain("/platform");
  });

  it("adds Platform for platform operators", () => {
    const p = paths({ ...base, role: "ADMIN", is_platform_admin: true });
    expect(p).toContain("/platform");
    expect(p).not.toContain("/admin/organization");
    expect(p[p.length - 1]).toBe("/settings");
  });
});
