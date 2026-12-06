"""Every persona prediction, with the exact inputs and the model version that produced it."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from common.choices import Gender


class Prediction(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="predictions")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="+")
    # PROTECT: a model version or label that predictions refer to cannot be deleted.
    model_version = models.ForeignKey("personas.ModelVersion", on_delete=models.PROTECT, related_name="predictions")
    persona_label = models.ForeignKey("personas.PersonaLabel", on_delete=models.PROTECT, related_name="predictions")

    age = models.PositiveSmallIntegerField(validators=[MinValueValidator(18), MaxValueValidator(100)])
    gender = models.CharField(max_length=20, choices=Gender.choices)  # stored, not used for clustering (D4)
    income = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(1)])
    spending_score = models.DecimalField(max_digits=5, decimal_places=2,
                                         validators=[MinValueValidator(1), MaxValueValidator(100)])
    activity_frequency = models.PositiveIntegerField(validators=[MaxValueValidator(1000)])
    extra_features = models.JSONField(default=dict, blank=True)

    cluster_id = models.PositiveSmallIntegerField()
    # Assignment certainty 1 - d1/d2 in [0, 1]. Not a probability (docs/ML_DATA_SPEC.md §8).
    confidence = models.FloatField(validators=[MinValueValidator(0.0), MaxValueValidator(1.0)])
    distance_to_centroid = models.FloatField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="pred_user_time_idx"),
            models.Index(fields=["persona_label"], name="pred_label_idx"),
            models.Index(fields=["created_at"], name="pred_time_idx"),
            models.Index(fields=["organization", "created_at"], name="pred_org_time_idx"),
        ]

    def __str__(self) -> str:
        return f"Prediction #{self.pk} for {self.user_id}"
