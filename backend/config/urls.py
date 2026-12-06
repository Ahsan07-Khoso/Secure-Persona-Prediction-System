"""Root URL configuration. Every API lives under /api/."""
from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from common.views import HealthView

api_patterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("auth/", include("accounts.urls")),
    path("organizations/", include("organizations.urls")),
    path("users/", include("accounts.user_urls")),
    path("personas/", include("personas.urls")),
    path("predictions/", include("predictions.urls")),
    path("activities/", include("activity.urls")),
    path("alerts/", include("alerts.urls")),
    path("security/", include("data_protection.urls")),
    path("files/", include("files.urls")),
    path("dashboard/", include("dashboard.urls")),
    path("recommendations/", include("recommendations.urls")),
    path("assistant/", include("assistant.urls")),
    path("notifications/", include("notifications.urls")),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

urlpatterns = [path("api/", include(api_patterns))]
if settings.ENABLE_DJANGO_ADMIN:
    urlpatterns.append(path("django-admin/", admin.site.urls))

# Single-service deployment: every other path is a React route (static assets are served by WhiteNoise).
if getattr(settings, "SERVE_FRONTEND", False):
    from common.spa import spa_index

    urlpatterns.append(re_path(r"^(?!api/|django-admin/|static/).*$", spa_index, name="spa"))

# Unknown URLs and crashes outside DRF views also answer in the JSON envelope (when DEBUG=False).
handler404 = "common.views.json_404"
handler500 = "common.views.json_500"
