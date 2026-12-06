"""
Liveness probe for hosting platforms and load balancers.

GET /healthz answers before SecurityMiddleware and host validation, because platform probes reach
the container over plain HTTP using an internal address (which would otherwise get an HTTPS redirect
or a DisallowedHost error). It reveals nothing: no database or version information. The detailed
check stays at /api/health/.
"""
from django.http import HttpResponse


class LivenessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info == "/healthz" and request.method in ("GET", "HEAD"):
            return HttpResponse("ok", content_type="text/plain")
        return self.get_response(request)
