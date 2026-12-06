/**
 * Authentication state for the whole app.
 *
 * The role stored here is used only to choose what to *show*. Every permission is enforced by the
 * backend; a user who edits this state in the browser still gets 403 from the API.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { authApi, type LoginOutcome } from "../api/authApi";
import { onSessionExpired, tokenStore } from "../api/client";
import type { User } from "../types/models";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  status: Status;
  user: User | null;
  isAdmin: boolean;
  /** Resolves with the user, or with a 2FA ticket when the account has two-factor authentication on. */
  login: (identifier: string, password: string) => Promise<LoginOutcome>;
  /** Second sign-in step for accounts with 2FA (also used after Google/Facebook/GitHub sign-in). */
  verifyMfa?: (ticket: string, code: string) => Promise<User>;
  /** Social sign-in: the server set the refresh cookie; load the session like a page reload does. */
  completeExternalLogin?: () => Promise<User>;
  logout: () => Promise<void>;
  setUser: (user: User) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUserState] = useState<User | null>(null);
  const bootstrapped = useRef(false);

  const clearSession = useCallback(() => {
    tokenStore.set(null);
    setUserState(null);
    setStatus("anonymous");
  }, []);

  useEffect(() => {
    onSessionExpired(clearSession);
    if (bootstrapped.current) return () => onSessionExpired(null);
    bootstrapped.current = true;
    authApi
      .restoreSession()
      .then(() => authApi.me())
      .then((me) => {
        setUserState(me);
        setStatus("authenticated");
      })
      .catch(() => clearSession());
    return () => onSessionExpired(null);
  }, [clearSession]);

  const signedIn = useCallback((me: User) => {
    setUserState(me);
    setStatus("authenticated");
    return me;
  }, []);

  const login = useCallback(async (identifier: string, password: string) => {
    const outcome = await authApi.login(identifier, password);
    if (outcome.kind === "signed_in") signedIn(outcome.user);
    return outcome;
  }, [signedIn]);

  const verifyMfa = useCallback(async (ticket: string, code: string) => signedIn(await authApi.verifyMfa(ticket, code)), [signedIn]);

  const completeExternalLogin = useCallback(async () => {
    await authApi.restoreSession();
    return signedIn(await authApi.me());
  }, [signedIn]);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const setUser = useCallback((next: User) => setUserState(next), []);

  const value = useMemo<AuthContextValue>(
    () => ({ status, user, isAdmin: user?.role === "ADMIN", login, verifyMfa, completeExternalLogin, logout, setUser }),
    [status, user, login, verifyMfa, completeExternalLogin, logout, setUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

export { AuthContext };
export type { AuthContextValue };
