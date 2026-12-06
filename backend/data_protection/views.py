from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from activity.serializers import user_ref
from activity.services import record_activity
from common.choices import ActivityAction
from common.permissions import IsAdmin
from common.responses import ok
from common.tenancy import is_platform_admin, org_id_of, tenant_filter

from .behavior import analyse
from .filters import SecurityEventFilter
from .models import DetectionRule, SecurityEvent
from .serializers import BehaviorProfileSerializer, DetectionRuleSerializer, EventStatusSerializer, SecurityEventSerializer

TAG = ["security"]


@extend_schema_view(
    list=extend_schema(tags=TAG, summary="Security events"),
    retrieve=extend_schema(tags=TAG, summary="Security event detail"),
)
class SecurityEventViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdmin]
    serializer_class = SecurityEventSerializer
    queryset = SecurityEvent.objects.select_related("user", "rule").order_by("-timestamp")
    filterset_class = SecurityEventFilter

    def get_queryset(self):
        return tenant_filter(super().get_queryset(), self.request.user)
    ordering_fields = ["timestamp", "severity", "last_seen_at"]
    http_method_names = ["get", "patch", "head", "options"]

    @extend_schema(tags=TAG, summary="Change investigation status", request=EventStatusSerializer,
                   responses={200: SecurityEventSerializer})
    def partial_update(self, request, pk=None):
        event = self.get_object()
        serializer = EventStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        before = event.status
        event.status = serializer.validated_data["status"]
        event.save(update_fields=["status"])
        record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                        description=f"Security event #{event.pk}: {before} -> {event.status}",
                        metadata={"security_event_id": event.pk, "before": before, "after": event.status})
        return ok(SecurityEventSerializer(event).data, "Event updated.")


def effective_rules(user) -> list[DetectionRule]:
    """One rule per code: the organisation's override where it has one, otherwise the platform default."""
    defaults = {r.code: r for r in DetectionRule.objects.filter(organization__isnull=True)}
    org_id = None if is_platform_admin(user) else org_id_of(user)
    if org_id is not None:
        defaults.update({r.code: r for r in DetectionRule.objects.filter(organization_id=org_id)})
    return [defaults[code] for code in sorted(defaults)]


class DetectionRuleViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """
    Rules are defined in code. Each organisation tunes its own copy (copy-on-write): the first
    change an organisation makes to a platform default creates its override; other organisations
    are unaffected. Platform operators tune the defaults.
    """

    permission_classes = [IsAdmin]
    serializer_class = DetectionRuleSerializer
    pagination_class = None
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return DetectionRule.objects.filter(pk__in=[r.pk for r in effective_rules(self.request.user)]).order_by("code")

    @extend_schema(tags=TAG, summary="Detection rules", responses={200: DetectionRuleSerializer(many=True)})
    def list(self, request, *args, **kwargs):
        return ok(DetectionRuleSerializer(effective_rules(request.user), many=True).data)

    @extend_schema(tags=TAG, summary="Tune a rule", request=DetectionRuleSerializer, responses={200: DetectionRuleSerializer})
    def partial_update(self, request, pk=None):
        rule = self.get_object()
        org_id = None if is_platform_admin(request.user) else org_id_of(request.user)
        if org_id is not None and rule.organization_id is None:
            # Copy-on-write: this organisation's first change creates its own copy of the default.
            rule = DetectionRule.objects.create(
                organization_id=org_id, code=rule.code, name=rule.name, description=rule.description,
                threshold=rule.threshold, window_minutes=rule.window_minutes, cooldown_minutes=rule.cooldown_minutes,
                severity=rule.severity, is_enabled=rule.is_enabled, parameters=dict(rule.parameters))
        serializer = DetectionRuleSerializer(rule, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        changes = {k: v for k, v in serializer.validated_data.items() if getattr(rule, k) != v}
        rule = serializer.save(updated_by=request.user)
        if changes:
            record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                            description=f"Detection rule {rule.code} changed: {', '.join(sorted(changes))}",
                            metadata={"rule": rule.code, "changes": changes})
        return ok(DetectionRuleSerializer(rule).data, "Rule updated.")


def _profile_response(user):
    profile = analyse(user)
    data = profile.as_dict()
    data.pop("user_id")
    data["user"] = user_ref(user)
    return ok(BehaviorProfileSerializer(data).data)


class MyBehaviorView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="My behaviour indicators", responses={200: BehaviorProfileSerializer})
    def get(self, request):
        return _profile_response(request.user)


class UserBehaviorView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="A user's behaviour indicators and anomaly score", responses={200: BehaviorProfileSerializer})
    def get(self, request, user_id: int):
        users = tenant_filter(get_user_model().objects.all(), request.user)
        return _profile_response(get_object_or_404(users, pk=user_id))


# ----------------------------------------------------------------------------- risk & reports
class MyRiskView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="My risk score and what affects it", responses={200: None})
    def get(self, request):
        from .risk import user_risk

        return ok(user_risk(request.user).as_dict())


class RiskRankingView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="Highest-risk users (explainable scores)", responses={200: None})
    def get(self, request):
        from .risk import ranked_users

        try:
            limit = max(1, min(int(request.query_params.get("limit", 20)), 100))
        except ValueError:
            limit = 20
        return ok(ranked_users(limit, viewer=request.user))


class SecurityReportView(APIView):
    """Admins download a PDF or CSV security report. Downloading is audited like any export."""

    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="Download the security report (?days=30&format=pdf|csv)",
                   responses={(200, "application/pdf"): None})
    def get(self, request):
        from django.http import HttpResponse
        from django.utils import timezone

        from . import engine
        from .report import collect, render_csv, render_pdf

        try:
            days = max(1, min(int(request.query_params.get("days", 30)), 365))
        except ValueError:
            days = 30
        fmt = request.query_params.get("format", "pdf").lower()
        data = collect(days, generated_by=request.user.username, viewer=request.user)
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M")
        if fmt == "csv":
            response = HttpResponse(render_csv(data), content_type="text/csv; charset=utf-8")
            filename = f"security-report-{stamp}.csv"
        else:
            response = HttpResponse(render_pdf(data), content_type="application/pdf")
            filename = f"security-report-{stamp}.pdf"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store"
        log = record_activity(ActivityAction.REPORT_EXPORT, request=request, status_code=200,
                              description=f"Downloaded security report ({days} days, {fmt.upper()})",
                              metadata={"days": days, "format": fmt})
        engine.on_export(request, rows=len(data["summary"]), resource="security_report", activity=log)
        return response
