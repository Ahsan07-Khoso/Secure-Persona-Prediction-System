from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from activity.serializers import ActivityLogSerializer
from alerts.serializers import AlertSerializer
from common.responses import ok

from . import services

TAG = ["dashboard"]
Summary = inline_serializer("DashboardSummary", {
    "scope": serializers.ChoiceField(choices=["system", "personal"]),
    "total_users": serializers.IntegerField(allow_null=True), "active_users": serializers.IntegerField(allow_null=True),
    "total_predictions": serializers.IntegerField(), "open_alerts": serializers.IntegerField(),
    "suspicious_activities": serializers.IntegerField(), "protected_files": serializers.IntegerField(),
})


class SummaryView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Stat cards (system-wide for admins, personal otherwise)", responses={200: Summary})
    def get(self, request):
        return ok(services.summary(request.user))


class ChartsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Chart series for the last N days",
                   parameters=[OpenApiParameter("days", int, description="1–365, default 30")])
    def get(self, request):
        try:
            days = int(request.query_params.get("days", 30))
        except ValueError:
            days = 30
        return ok(services.charts(request.user, days))


class RecentActivityView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Latest activity", responses={200: ActivityLogSerializer(many=True)})
    def get(self, request):
        return ok(ActivityLogSerializer(services.recent_activity(request.user), many=True).data)


class RecentAlertsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Latest alerts", responses={200: AlertSerializer(many=True)})
    def get(self, request):
        return ok(AlertSerializer(services.recent_alerts(request.user), many=True).data)
