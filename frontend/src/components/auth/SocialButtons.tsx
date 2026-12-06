
import { useEffect, useState } from "react";
import { authApi } from "../../api/authApi";
import type { SocialProvider } from "../../types/models";
import { cn } from "../../utils/cn";

// Social provider styling.
const STYLE: Record<string, string> = {
  google: "bg-white text-slate-800 border-slate-300",
  facebook: "bg-[#1877F2] text-white border-[#1877F2]",
  github: "bg-slate-900 text-white border-slate-900 dark:bg-slate-700",
};

// Validate providers before rendering them.
function isValidProvider(value: unknown): value is SocialProvider {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const provider = value as Record<string, unknown>;

  return (
    typeof provider.id === "string" &&
    ["google", "facebook", "github"].includes(provider.id) &&
    typeof provider.name === "string" &&
    provider.name.trim().length > 0
  );
}

/**
 * Continue with Google, Facebook or GitHub.
 *
 * Only valid providers configured on the backend are displayed.
 * Failed or malformed API responses will not crash the login page.
 */

export function SocialButtons({
  next = "/dashboard",
}: {
  next?: string;
}) {
  const [providers, setProviders] = useState<SocialProvider[]>([]);

  useEffect(() => {
    let alive = true;

    async function loadProviders() {
      try {
        const response = await authApi.socialProviders();

        // Protect against undefined, null, HTML or invalid API responses.
        if (!Array.isArray(response)) {
          console.warn("Invalid social providers API response.");

          if (alive) {
            setProviders([]);
          }

          return;
        }

        const validProviders = response.filter(isValidProvider);

        if (alive) {
          setProviders(validProviders);
        }
      } catch (error) {
        // Social login failure must not prevent normal password login.
        console.warn("Social providers could not be loaded.", error);

        if (alive) {
          setProviders([]);
        }
      }
    }

    void loadProviders();

    return () => {
      alive = false;
    };
  }, []);

  // Hide social login when no valid providers are available.
  if (!Array.isArray(providers) || providers.length === 0) {
    return null;
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3 text-xs font-semibold uppercase tracking-wide text-ink-muted">
        <span className="h-px flex-1 bg-line" />

        or

        <span className="h-px flex-1 bg-line" />
      </div>

      {providers.map((provider) => (
        <a
          key={provider.id}
          href={authApi.socialStartUrl(provider.id, next)}
          className="flex h-12 w-full items-center justify-center gap-3 rounded-xl border border-line bg-surface font-semibold text-ink transition hover:bg-subtle"
        >
          <span
            className={cn(
              "flex h-6 w-6 items-center justify-center rounded-full border text-xs font-black",
              STYLE[provider.id] ??
                "bg-surface text-ink border-line"
            )}
            aria-hidden="true"
          >
            {provider.name.charAt(0).toUpperCase()}
          </span>

          Continue with {provider.name}
        </a>
      ))}
    </div>
  );
}

/**
 * User-friendly social authentication error messages.
 */

const SOCIAL_ERRORS: Record<string, string> = {
  cancelled: "Sign-in was cancelled.",

  expired:
    "The sign-in attempt took too long. Try again.",

  state_mismatch:
    "The sign-in response couldn't be verified. Try again.",

  email_unverified:
    "Your account at that provider has no verified email address, so we can't sign you in with it.",

  already_linked:
    "That account is already linked to a different user.",

  no_organization:
    "Your email isn't linked to a company here yet. Use your company's invite link to create your account first, then link Google/Facebook/GitHub.",

  organization_suspended:
    "Your organisation's access is suspended. Contact your administrator.",

  account_locked:
    "This account is temporarily locked after repeated failed sign-ins.",

  account_disabled:
    "This account has been deactivated. Contact an administrator.",

  email_not_verified:
    "Confirm your email address first. Check your inbox for the verification link.",

  provider_not_configured:
    "That sign-in option isn't available.",

  token_exchange_failed:
    "The provider didn't accept the sign-in. Try again.",

  provider_error:
    "The provider returned an error. Try again later.",

  provider_unreachable:
    "Couldn't reach the provider. Check your connection and try again.",

  profile_incomplete:
    "The provider didn't share the details we need.",
};

export function socialErrorMessage(
  code: string | null
): string | null {
  if (!code) {
    return null;
  }

  return (
    SOCIAL_ERRORS[code] ??
    "Social sign-in failed. Try again or use your password."
  );
}
