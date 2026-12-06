"""
Single-service deployment: Django serves the built React app (frontend/dist).

* Static files (JS/CSS/images) are served by WhiteNoise from FRONTEND_DIST (see prod settings).
* Any other non-API path returns index.html, so React Router handles client-side routes such as
  /dashboard or /verify-email after a full page load.
* SecurityHeadersMiddleware adds the headers Nginx adds in the VPS deployment (CSP etc.).
"""
from django.conf import settings
from django.http import Http404, HttpResponse

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")


def spa_index(request, *args, **kwargs):
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("Frontend build not found. Run `npm run build` in frontend/.")
    response = HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"  # always fetch the latest index.html; hashed assets are cached forever
    return response


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return response
