"""Security / DLP routes, mounted at /api/security/."""
from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

app_name = "security"
router = SimpleRouter()
router.register("events", views.SecurityEventViewSet, basename="event")
router.register("rules", views.DetectionRuleViewSet, basename="rule")

urlpatterns = [
    path("behavior/me/", views.MyBehaviorView.as_view(), name="behavior-me"),
    path("behavior/<int:user_id>/", views.UserBehaviorView.as_view(), name="behavior-user"),
    path("risk/me/", views.MyRiskView.as_view(), name="risk-me"),
    path("risk/", views.RiskRankingView.as_view(), name="risk-ranking"),
    path("report/", views.SecurityReportView.as_view(), name="report"),
    *router.urls,
]
