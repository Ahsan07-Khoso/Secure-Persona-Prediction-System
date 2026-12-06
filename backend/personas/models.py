"""
Trained model versions and their persona labels.

The ML model outputs integer cluster IDs only. Human-readable persona names live in
PersonaLabel, so an administrator can rename a persona without touching ML code or retraining.
"""
from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

hex_color = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Enter a hex colour such as #2B5A8C.")


class ModelVersion(models.Model):
    version = models.CharField(max_length=64, unique=True)
    algorithm = models.CharField(max_length=30, default="kmeans")
    n_clusters = models.PositiveSmallIntegerField()
    feature_names = models.JSONField(default=list)
    silhouette_score = models.FloatField(null=True, blank=True)
    davies_bouldin = models.FloatField(null=True, blank=True)
    inertia = models.FloatField(null=True, blank=True)
    trained_rows = models.PositiveIntegerField()
    # Relative to settings.ML_SAVED_MODELS_DIR. Internal only: never serialised to the API.
    artifact_dir = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)
    # At most one active version. MySQL has no partial unique indexes, so the activation
    # service enforces this inside a transaction with row locks (Phase 7).
    is_active = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @classmethod
    def get_active(cls) -> "ModelVersion | None":
        return cls.objects.filter(is_active=True).prefetch_related("labels").first()

    def __str__(self) -> str:
        return self.version


class PersonaLabel(models.Model):
    model_version = models.ForeignKey(ModelVersion, on_delete=models.CASCADE, related_name="labels")
    cluster_id = models.PositiveSmallIntegerField()
    key = models.SlugField(max_length=50, help_text="Stable identifier used by recommendations and filters.")
    label = models.CharField(max_length=60)
    description = models.CharField(max_length=300, blank=True)
    color = models.CharField(max_length=7, default="#2B5A8C", validators=[hex_color])

    class Meta:
        ordering = ["model_version", "cluster_id"]
        constraints = [
            models.UniqueConstraint(fields=["model_version", "cluster_id"], name="uniq_label_per_cluster"),
            models.UniqueConstraint(fields=["model_version", "key"], name="uniq_label_key_per_version"),
        ]

    def __str__(self) -> str:
        return f"{self.label} ({self.model_version.version} #{self.cluster_id})"


class PersonaProfile(models.Model):
    """Points a user to their latest prediction (no duplicated feature columns — Decision D1)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.CASCADE,
                                related_name="persona_profile")
    current_prediction = models.ForeignKey("predictions.Prediction", null=True, blank=True,
                                           on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Persona profile of {self.user}"
