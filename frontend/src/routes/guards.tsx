import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { LoadingState } from "../components/ui/StateViews";
import { ForbiddenPage } from "../pages/ErrorPages";

function FullPageLoading() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <LoadingState label="Checking your session…" />
    </div>
  );
}

/** Requires a signed-in user; otherwise sends them to /login and back afterwards. */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <FullPageLoading />;
  if (status === "anonymous") return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  return <>{children}</>;
}

/** UX guard only. The API independently rejects non-admin requests with 403. */
export function AdminRoute({ children }: { children: ReactNode }) {
  const { isAdmin } = useAuth();
  return isAdmin ? <>{children}</> : <ForbiddenPage />;
}

/** Login/register are pointless when already signed in. */
export function GuestRoute({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === "loading") return <FullPageLoading />;
  if (status === "authenticated") return <Navigate to="/dashboard" replace />;
  return <>{children}</>;
}

/** Platform operators (superusers who belong to no company). UX only; the API enforces it too. */
export function PlatformRoute({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user?.is_platform_admin ? <>{children}</> : <ForbiddenPage />;
}
