"""Model version registration, activation and loading of the active predictor."""
from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.db import transaction

from common.exceptions import ModelUnavailable
from ml_models.predict_persona import PersonaPredictor, PredictorError, load_predictor

from .models import ModelVersion, PersonaLabel


def artifact_path(relative: str) -> Path:
    """Resolve a version folder inside ML_SAVED_MODELS_DIR, refusing anything that escapes it."""
    root = Path(settings.ML_SAVED_MODELS_DIR).resolve()
    path = (root / relative).resolve()
    if root not in path.parents:
        raise PredictorError("Model folder is outside the saved-models directory.")
    return path


@transaction.atomic
def register_model_version(version: str) -> ModelVersion:
    """
    Create the ModelVersion and its PersonaLabels from saved_models/<version>/metadata.json.
    Idempotent: registering the same version again returns the existing row unchanged
    (so admin label edits are never overwritten).
    """
    existing = ModelVersion.objects.filter(version=version).first()
    if existing:
        return existing
    folder = artifact_path(version)
    meta_file = folder / "metadata.json"
    if not meta_file.exists():
        raise PredictorError(f"No metadata.json for version {version}.")
    meta = json.loads(meta_file.read_text())
    PersonaPredictor(folder)  # fail now, not at the first prediction, if the artifacts are unusable

    evaluation = meta.get("evaluation", {})
    mv = ModelVersion.objects.create(
        version=meta["version"],
        algorithm=meta.get("algorithm", "kmeans"),
        n_clusters=meta["k_selection"]["chosen_k"],
        feature_names=meta["feature_names"],
        silhouette_score=evaluation.get("silhouette"),
        davies_bouldin=evaluation.get("davies_bouldin"),
        inertia=evaluation.get("inertia"),
        trained_rows=meta["trained_rows"],
        artifact_dir=version,
        metadata={k: meta[k] for k in ("profile_id", "dataset_sha256", "reference_year", "k_selection",
                                        "k_sweep", "sensitivity", "stability_adjusted_rand_index",
                                        "cluster_sizes", "environment") if k in meta},
    )
    PersonaLabel.objects.bulk_create(
        PersonaLabel(model_version=mv, cluster_id=l["cluster_id"], key=l["key"], label=l["label"],
                     description=l["description"][:300], color=l["color"])
        for l in meta["default_labels"]
    )
    return mv


@transaction.atomic
def activate_model_version(model_version: ModelVersion) -> ModelVersion:
    """Make exactly one version active. Row locks stop two concurrent activations both winning."""
    list(ModelVersion.objects.select_for_update().filter(is_active=True))
    load_predictor(str(artifact_path(model_version.artifact_dir)))  # refuse to activate a broken model
    ModelVersion.objects.filter(is_active=True).exclude(pk=model_version.pk).update(is_active=False)
    if not model_version.is_active:
        model_version.is_active = True
        model_version.save(update_fields=["is_active"])
    return model_version


def get_active_model() -> tuple[ModelVersion, PersonaPredictor]:
    mv = ModelVersion.get_active()
    if mv is None:
        raise ModelUnavailable()
    try:
        return mv, load_predictor(str(artifact_path(mv.artifact_dir)))
    except (PredictorError, OSError, ValueError) as exc:
        raise ModelUnavailable("The active persona model can't be loaded. Retrain or activate another version.") from exc
