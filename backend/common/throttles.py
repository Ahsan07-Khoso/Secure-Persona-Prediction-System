from rest_framework.throttling import ScopedRateThrottle


class ScopedActionThrottle(ScopedRateThrottle):
    """Apply the view's throttle_scope only to the actions listed in view.throttle_actions (e.g. create)."""

    def allow_request(self, request, view):
        if getattr(view, "action", None) not in getattr(view, "throttle_actions", ()):
            return True
        return super().allow_request(request, view)
