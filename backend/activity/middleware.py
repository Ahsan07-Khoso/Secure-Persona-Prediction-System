"""
Records API requests that were rejected (401, 403, 429) and feeds them to the DLP engine's
UNAUTHORIZED_BURST rule. Requests that already wrote their own log entry (e.g. a blocked
confidential-file download) are skipped, so nothing is counted twice.

Not counted:
  * expired/invalid access tokens (error_code TOKEN_INVALID): the frontend refreshes these
    automatically, and several parallel requests can hit an expiry at once;
  * the sign-in, refresh and logout endpoints, which have their own detection rules.
"""
from common.choices import ActivityAction, ActivitySeverity

EXCLUDED_PREFIXES = ("/api/auth/login/", "/api/auth/token/refresh/", "/api/auth/logout/", "/api/health/")
WATCHED_STATUSES = {401, 403, 429}


class UnauthorizedRequestMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if self._should_record(request, response):
            self._record(request, response)
        return response

    @staticmethod
    def _should_record(request, response) -> bool:
        if response.status_code not in WATCHED_STATUSES or not request.path.startswith("/api/"):
            return False
        if request.path.startswith(EXCLUDED_PREFIXES) or getattr(request, "_activity_logged", False):
            return False
        data = getattr(response, "data", None)
        code = data.get("error_code") if isinstance(data, dict) else None
        # Policy states the frontend handles (set up 2FA, organisation suspended) are not attacks.
        return code not in ("TOKEN_INVALID", "MFA_SETUP_REQUIRED", "ORGANIZATION_SUSPENDED")

    @staticmethod
    def _record(request, response) -> None:
        # Imported lazily: middleware is loaded before apps are fully ready.
        from activity.services import record_activity
        from data_protection import engine

        data = getattr(response, "data", None)
        code = data.get("error_code") if isinstance(data, dict) else f"HTTP_{response.status_code}"
        user = getattr(request, "user", None)
        user = user if user is not None and user.is_authenticated else None
        try:
            log = record_activity(
                ActivityAction.UNAUTHORIZED_REQUEST, request=request, user=user, status_code=response.status_code,
                severity=ActivitySeverity.LOW,
                description=f"{request.method} {request.path[:180]} rejected ({code})",
                metadata={"error_code": code},
            )
            engine.on_unauthorized_request(request, activity=log)
        except Exception:  # noqa: BLE001 - monitoring must never turn a 403 into a 500
            import logging
            logging.getLogger("activity").exception("Failed to record unauthorized request")
