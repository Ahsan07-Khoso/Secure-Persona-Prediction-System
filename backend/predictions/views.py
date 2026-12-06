from datetime import timedelta

from django.conf import settings
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action

from activity.services import record_activity
from common.choices import ActivityAction
from common.csv_export import rows_to_csv
from common.permissions import OwnedQuerysetMixin
from common.throttles import ScopedActionThrottle
from data_protection import engine
from common.responses import created, ok
from recommendations.serializers import RecommendationSerializer
from recommendations.services import recommendations_for

from .filters import PredictionFilter
from .models import Prediction
from .serializers import PredictionInputSerializer, PredictionSerializer
from .services import create_prediction

TAG = ["predictions"]
Stats = inline_serializer("PredictionStats", {
    "total": serializers.IntegerField(),
    "by_persona": serializers.ListField(child=serializers.DictField()),
    "per_day": serializers.ListField(child=serializers.DictField()),
})


@extend_schema_view(
    list=extend_schema(tags=TAG, summary="Prediction history (own; admins see all)"),
    retrieve=extend_schema(tags=TAG, summary="Prediction detail"),
)
class PredictionViewSet(OwnedQuerysetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PredictionSerializer
    queryset = Prediction.objects.select_related("user", "persona_label", "model_version").order_by("-created_at")
    filterset_class = PredictionFilter
    ordering_fields = ["created_at", "confidence"]
    throttle_classes = [ScopedActionThrottle]
    throttle_scope = "predict"
    throttle_actions = ("create",)

    @extend_schema(tags=TAG, summary="Predict a persona", request=PredictionInputSerializer,
                   responses={201: PredictionSerializer, 503: OpenApiResponse(description="MODEL_UNAVAILABLE")})
    def create(self, request):
        serializer = PredictionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        prediction = create_prediction(user=request.user, data=serializer.validated_data, request=request)
        data = PredictionSerializer(prediction).data
        data["recommendations"] = RecommendationSerializer(recommendations_for(prediction.persona_label.key), many=True).data
        return created(data, f"Predicted persona: {prediction.persona_label.label}")

    @extend_schema(tags=TAG, summary="Prediction statistics", responses={200: Stats})
    @action(detail=False, methods=["get"])
    def stats(self, request):
        qs = self.filter_queryset(self.get_queryset())
        by_persona = (qs.values("persona_label__key", "persona_label__label", "persona_label__color")
                      .annotate(count=Count("id")).order_by("-count"))
        since = timezone.now() - timedelta(days=30)
        per_day = (qs.filter(created_at__gte=since).annotate(day=TruncDate("created_at"))
                   .values("day").annotate(count=Count("id")).order_by("day"))
        return ok({
            "total": qs.count(),
            "by_persona": [{"key": r["persona_label__key"], "label": r["persona_label__label"],
                            "color": r["persona_label__color"], "count": r["count"]} for r in by_persona],
            "per_day": [{"date": r["day"].isoformat(), "count": r["count"]} for r in per_day],
        })

    @extend_schema(tags=TAG, summary="Export predictions as CSV (recorded as a data export)",
                   responses={(200, "text/csv"): OpenApiResponse(description="CSV file")})
    @action(detail=False, methods=["get"])
    def export(self, request):
        qs = self.filter_queryset(self.get_queryset())
        total = qs.count()
        limit = settings.EXPORT_MAX_ROWS
        rows = [
            (p.created_at.isoformat(timespec="seconds"), p.user.username, p.age, p.gender, float(p.income),
             float(p.spending_score), p.activity_frequency, p.persona_label.label, p.confidence, p.model_version.version)
            for p in qs[:limit]
        ]
        body = rows_to_csv(["created_at", "user", "age", "gender", "income", "spending_score", "activity_frequency",
                            "persona", "assignment_certainty", "model_version"], rows)
        log = record_activity(ActivityAction.DATA_EXPORT, request=request, status_code=200,
                        description=f"Exported {len(rows)} predictions to CSV",
                        metadata={"resource": "predictions", "rows": len(rows), "matching_rows": total,
                                  "truncated": total > limit, "filters": {k: v for k, v in request.query_params.items()}})
        engine.on_export(request, rows=len(rows), resource="predictions", activity=log)
        response = HttpResponse(body, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="predictions-{timezone.now():%Y%m%d-%H%M}.csv"'
        response["X-Content-Type-Options"] = "nosniff"
        return response

    @extend_schema(tags=TAG, summary="Recommendations for this prediction as a text file (download)",
                   responses={(200, "text/plain"): OpenApiResponse(description="Text file")})
    @action(detail=True, methods=["get"], url_path="recommendations-file")
    def recommendations_file(self, request, pk=None):
        from recommendations.services import recommendation_text

        prediction = self.get_object()
        body = recommendation_text(prediction)
        log = record_activity(ActivityAction.DATA_EXPORT, request=request, status_code=200,
                              description=f"Downloaded recommendations for prediction #{prediction.pk}",
                              metadata={"resource": "recommendations", "prediction_id": prediction.pk, "rows": 1})
        engine.on_export(request, rows=1, resource="recommendations", activity=log)
        response = HttpResponse(body, content_type="text/plain; charset=utf-8")
        response["Content-Disposition"] = (f'attachment; filename="recommendations-{prediction.persona_label.key}-'
                                           f'{prediction.pk}.txt"')
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "no-store"
        return response

    @extend_schema(tags=TAG, summary="Save the recommendations as a protected (encrypted) file you can share",
                   request=None, responses={201: None})
    @recommendations_file.mapping.post
    def save_recommendations_file(self, request, pk=None):
        from files.serializers import ProtectedFileSerializer
        from files.services import store_generated_file
        from recommendations.services import recommendation_text

        prediction = self.get_object()
        if prediction.user_id != request.user.pk:
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("You can only save recommendations from your own predictions.")
        sensitivity = request.data.get("sensitivity", "INTERNAL") if hasattr(request, "data") else "INTERNAL"
        if sensitivity not in ("PUBLIC", "INTERNAL", "CONFIDENTIAL"):
            sensitivity = "INTERNAL"
        f = store_generated_file(
            request, filename=f"recommendations-{prediction.persona_label.key}-{prediction.pk}.txt",
            content=recommendation_text(prediction).encode("utf-8"), sensitivity=sensitivity,
            description=f"Recommendations for persona '{prediction.persona_label.label}' (prediction #{prediction.pk})")
        return created(ProtectedFileSerializer(f, context={"request": request}).data,
                       f"Saved as {f.original_filename} in your protected files.")

