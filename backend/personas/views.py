import json

from django.conf import settings
from django.http import FileResponse
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from activity.services import record_activity
from common.choices import ActivityAction
from common.exceptions import ModelUnavailable
from common.permissions import IsAdmin, IsGlobalAdmin
from common.responses import ok
from predictions.serializers import PredictionSerializer

from .models import ModelVersion, PersonaLabel
from .serializers import ModelVersionSerializer, PersonaLabelSerializer
from .services import activate_model_version

TAG = ["personas"]
ActiveModel = inline_serializer("ActiveModel", {
    "model_version": serializers.CharField(), "feature_names": serializers.ListField(child=serializers.CharField()),
    "labels": PersonaLabelSerializer(many=True),
})


class ActiveLabelsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="Personas of the active model", responses={200: ActiveModel})
    def get(self, request):
        mv = ModelVersion.get_active()
        if mv is None:
            raise ModelUnavailable()
        return ok({"model_version": mv.version, "feature_names": mv.feature_names,
                   "labels": PersonaLabelSerializer(mv.labels.all(), many=True).data})


class MyPersonaView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="My latest persona (null if none yet)", responses={200: PredictionSerializer})
    def get(self, request):
        profile = getattr(request.user, "persona_profile", None)
        prediction = profile.current_prediction if profile else None
        return ok(PredictionSerializer(prediction).data if prediction else None)


class ModelListView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="All trained model versions", responses={200: ModelVersionSerializer(many=True)})
    def get(self, request):
        versions = ModelVersion.objects.prefetch_related("labels").order_by("-created_at")
        return ok(ModelVersionSerializer(versions, many=True).data)


class ActivateModelView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(tags=TAG, summary="Make a model version active", request=None, responses={200: ModelVersionSerializer})
    def post(self, request, pk: int):
        mv = get_object_or_404(ModelVersion, pk=pk)
        activate_model_version(mv)
        record_activity(ActivityAction.MODEL_MANAGEMENT, request=request, status_code=200,
                        description=f"Activated persona model {mv.version}", metadata={"model_version": mv.version})
        mv.refresh_from_db()
        return ok(ModelVersionSerializer(mv).data, f"{mv.version} is now active.")


class PersonaLabelView(APIView):
    permission_classes = [IsGlobalAdmin]

    @extend_schema(tags=TAG, summary="Rename a persona", request=PersonaLabelSerializer, responses={200: PersonaLabelSerializer})
    def patch(self, request, pk: int):
        label = get_object_or_404(PersonaLabel.objects.select_related("model_version"), pk=pk)
        before = {"label": label.label, "color": label.color}
        serializer = PersonaLabelSerializer(label, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        label = serializer.save()
        record_activity(ActivityAction.MODEL_MANAGEMENT, request=request, status_code=200,
                        description=f"Renamed persona '{before['label']}' to '{label.label}'",
                        metadata={"label_id": label.pk, "before": before, "after": {"label": label.label, "color": label.color}})
        return ok(PersonaLabelSerializer(label).data, "Persona label saved.")


PLOTS = {"elbow", "silhouette", "supervised_comparison", "rf_confusion_matrix"}


def _artifact_dir(mv: ModelVersion):
    return settings.ML_SAVED_MODELS_DIR / mv.artifact_dir


class ModelComparisonView(APIView):
    """Random Forest / Decision Tree trained on the K-Means personas (ml_models/supervised_comparison.py)."""

    def get_permissions(self):
        return [IsGlobalAdmin()] if self.request.method == "POST" else [IsAdmin()]

    @extend_schema(tags=TAG, summary="Supervised model comparison report", responses={200: None, 404: OpenApiResponse()})
    def get(self, request, pk: int):
        mv = get_object_or_404(ModelVersion, pk=pk)
        path = _artifact_dir(mv) / "supervised_comparison.json"
        if not path.exists():
            raise NotFound("No comparison has been run for this model yet.")
        return ok(json.loads(path.read_text()))

    @extend_schema(tags=TAG, summary="Run the comparison now (takes a few seconds)", request=None, responses={200: None})
    def post(self, request, pk: int):
        from ml_models.supervised_comparison import compare

        mv = get_object_or_404(ModelVersion, pk=pk)
        data = settings.ML_RAW_DATA_DIR / "marketing_campaign.csv"
        if not data.exists():
            raise NotFound("The training dataset isn't available on this server.")
        report = compare(_artifact_dir(mv), data)
        record_activity(ActivityAction.MODEL_MANAGEMENT, request=request, status_code=200,
                        description=f"Ran supervised comparison for {mv.version} (best: {report['best_model']})",
                        metadata={"model_version": mv.version, "best_model": report["best_model"]})
        return ok(report, "Comparison finished.")


class ModelPlotView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="A training plot (PNG)", responses={(200, "image/png"): OpenApiResponse()})
    def get(self, request, pk: int, name: str):
        mv = get_object_or_404(ModelVersion, pk=pk)
        if name not in PLOTS:  # fixed whitelist: no user-controlled paths
            raise NotFound()
        path = _artifact_dir(mv) / f"{name}.png"
        if not path.exists():
            raise NotFound()
        response = FileResponse(open(path, "rb"), content_type="image/png")
        response["Cache-Control"] = "private, max-age=300"
        return response


# ----------------------------------------------------------------------------- protected persona view
class PersonaRevealSerializer(serializers.Serializer):
    cluster_id = serializers.IntegerField(min_value=0, max_value=50)
    password = serializers.CharField(trim_whitespace=False, max_length=128, required=False, allow_blank=True)
    code = serializers.CharField(max_length=20, required=False, allow_blank=True)


class PersonaRevealView(APIView):
    """
    Password-protected persona view: the user enters the cluster number from their prediction and
    re-enters their password (step-up authentication) to see the full persona and its
    recommendations. A wrong password counts towards the same lockout as a failed sign-in, so this
    can't be used to guess a password, and every view is recorded in the audit trail.
    Accounts created through Google/Facebook/GitHub (no password) confirm with their 2FA code.
    """

    permission_classes = [IsAuthenticated]
    throttle_scope = "reveal"

    def get_throttles(self):
        from rest_framework.throttling import ScopedRateThrottle

        return [ScopedRateThrottle()]

    @extend_schema(tags=TAG, summary="See a persona by cluster number (re-enter your password)",
                   request=PersonaRevealSerializer, responses={200: None, 403: OpenApiResponse(description="STEP_UP_FAILED")})
    def post(self, request):
        from accounts import mfa
        from accounts.views import _record_failed
        from common.exceptions import StepUpFailed
        from recommendations.serializers import RecommendationSerializer
        from recommendations.services import recommendations_for

        serializer = PersonaRevealSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, data = request.user, serializer.validated_data
        if user.has_usable_password():
            confirmed = user.check_password(data.get("password") or "")
        elif user.mfa_enabled:
            confirmed = mfa.verify_code(user, data.get("code") or "") is not None
        else:
            raise StepUpFailed("Set a password (or turn on two-factor authentication) to view protected personas.")
        if not confirmed:
            _record_failed(request, user, user.username, "wrong password on protected persona view")
            raise StepUpFailed()

        mv = ModelVersion.get_active()
        if mv is None:
            raise ModelUnavailable()
        label = mv.labels.filter(cluster_id=data["cluster_id"]).first()
        if label is None:
            raise NotFound(f"There is no cluster {data['cluster_id']} in the active model (clusters 0-{mv.n_clusters - 1}).")
        mine = user.predictions.filter(model_version=mv, cluster_id=label.cluster_id)
        record_activity(ActivityAction.PERSONA_VIEW, request=request, status_code=200,
                        description=f"Viewed protected persona '{label.label}' (cluster {label.cluster_id})",
                        metadata={"cluster_id": label.cluster_id, "persona": label.key})
        return ok({
            "model_version": mv.version,
            "persona": PersonaLabelSerializer(label).data,
            "recommendations": RecommendationSerializer(recommendations_for(label.key), many=True).data,
            "your_predictions_in_cluster": mine.count(),
            "latest_prediction": PredictionSerializer(mine.select_related("persona_label", "model_version").first()).data
            if mine.exists() else None,
        }, f"Persona: {label.label}")
