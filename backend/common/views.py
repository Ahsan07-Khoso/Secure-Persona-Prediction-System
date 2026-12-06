from django.db import connection
from django.http import JsonResponse
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """Liveness + database connectivity check. Used to verify frontend-backend wiring."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes: list = []

    @extend_schema(tags=["system"], summary="Service health")
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            db_ok = True
        except Exception:  # noqa: BLE001 - report status without leaking details
            db_ok = False
        return Response(
            {"success": db_ok, "message": "ok" if db_ok else "database unavailable",
             "data": {"service": "api", "database": "up" if db_ok else "down"}},
            status=200 if db_ok else 503,
        )


def _json_error(status: int, code: str, message: str):
    return JsonResponse({"success": False, "message": message, "error_code": code, "errors": {}}, status=status)


def json_404(request, exception=None):
    """Django-level 404 (unknown URL) in the API envelope instead of an HTML page."""
    return _json_error(404, "NOT_FOUND", "Not found.")


def json_500(request):
    return _json_error(500, "SERVER_ERROR", "The server hit an error. Try again later.")
