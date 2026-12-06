import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AuthLayout } from "../../layouts/AuthLayout";
import { LoadingState, FormError } from "../../components/ui/StateViews";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";

/**
 * Landing page after Google/Facebook/GitHub sign-in. The server already set the HttpOnly refresh
 * cookie; this page exchanges it for an access token (the same step as a page reload) and moves on.
 */
export default function SocialCompletePage() {
  const { completeExternalLogin } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const next = params.get("next") ?? "/dashboard";
    completeExternalLogin!()
      .then((me) => {
        toast.success(`Welcome, ${me.first_name || me.username}!`);
        navigate(next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard", { replace: true });
      })
      .catch(() => setError("We couldn't finish signing you in. Try again."));
  }, [completeExternalLogin, navigate, params, toast]);

  return (
    <AuthLayout title="Signing you in" subtitle="Finishing social sign-in…">
      {error ? (
        <div className="space-y-4">
          <FormError message={error} />
          <Link to="/login" className="font-semibold text-brand hover:underline">Back to sign in</Link>
        </div>
      ) : (
        <LoadingState label="Almost there…" />
      )}
    </AuthLayout>
  );
}
