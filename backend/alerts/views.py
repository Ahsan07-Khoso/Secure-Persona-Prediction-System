from django.db.models import Count, Q
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action

from common.choices import AlertStatus, Severity
from common.permissions import IsAdmin, OwnedQuerysetMixin
from common.responses import ok

from . import services
from .filters import AlertFilter
from .models import Alert
from .serializers import AlertSerializer, ResolveSerializer

TAG = ["alerts"]
Stats = inline_serializer("AlertStats", {
    "open_by_severity": serializers.DictField(child=serializers.IntegerField()),
    "by_status": serializers.DictField(child=serializers.IntegerField()),
})


@extend_schema_view(
    list=extend_schema(tags=TAG, summary="Alerts (own; admins see all)"),
    retrieve=extend_schema(tags=TAG, summary="Alert detail"),
)
class AlertViewSet(OwnedQuerysetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AlertSerializer
    queryset = Alert.objects.select_related("user", "acknowledged_by", "resolved_by").order_by("-created_at")
    filterset_class = AlertFilter
    ordering_fields = ["created_at", "severity", "status"]

    def get_permissions(self):
        if self.action in {"acknowledge", "resolve"}:
            return [IsAdmin()]
        return super().get_permissions()

    @extend_schema(tags=TAG, summary="Alert counts", responses={200: Stats})
    @action(detail=False, methods=["get"])
    def stats(self, request):
        qs = self.get_queryset()  # already limited to the user's own alerts for non-admins
        open_q = Q(status__in=[AlertStatus.NEW, AlertStatus.ACKNOWLEDGED])
        agg = qs.aggregate(
            **{f"open_{s}": Count("id", filter=open_q & Q(severity=s)) for s in Severity.values},
            **{f"status_{s}": Count("id", filter=Q(status=s)) for s in AlertStatus.values},
        )
        return ok({
            "open_by_severity": {s: agg[f"open_{s}"] for s in Severity.values},
            "by_status": {s: agg[f"status_{s}"] for s in AlertStatus.values},
        })

    @extend_schema(tags=TAG, summary="Acknowledge (admin)", request=None,
                   responses={200: AlertSerializer, 409: OpenApiResponse(description="INVALID_STATE")})
    @action(detail=True, methods=["post"])
    def acknowledge(self, request, pk=None):
        alert = services.acknowledge_alert(self.get_object().pk, by=request.user, request=request)
        return ok(AlertSerializer(alert).data, "Alert acknowledged.")

    @extend_schema(tags=TAG, summary="Resolve with a note (admin)", request=ResolveSerializer,
                   responses={200: AlertSerializer, 409: OpenApiResponse(description="INVALID_STATE")})
    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        serializer = ResolveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        alert = services.resolve_alert(self.get_object().pk, by=request.user,
                                       note=serializer.validated_data["resolution_note"], request=request)
        return ok(AlertSerializer(alert).data, "Alert resolved.")
