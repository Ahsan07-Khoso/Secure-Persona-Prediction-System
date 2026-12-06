"""
Inference for a trained persona model. No Django dependency.

The model is loaded once per process and cached (predictions never retrain anything).
Assignment certainty = 1 − d1/d2, where d1/d2 are the distances (in scaled feature space) to the
nearest and second-nearest centroids. It is NOT a probability and NOT an accuracy figure.
"""
from __future__ import annotations

import json
import logging
import math
import warnings
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Mapping

import numpy as np

logger = logging.getLogger("ml.predict")


class PredictorError(RuntimeError):
    """The model artifacts are missing or unusable."""


@dataclass(frozen=True)
class PredictionOutput:
    cluster_id: int
    certainty: float          # 1 - d1/d2, in [0, 1]
    distance: float           # d1: distance to the assigned centroid (scaled units)
    distances: tuple[float, ...]


class PersonaPredictor:
    def __init__(self, artifact_dir: str | Path):
        self.artifact_dir = Path(artifact_dir)
        meta_path = self.artifact_dir / "metadata.json"
        if not meta_path.exists():
            raise PredictorError(f"metadata.json not found in {self.artifact_dir.name}")
        self.metadata = json.loads(meta_path.read_text())
        self.version: str = self.metadata["version"]
        self.feature_names: list[str] = list(self.metadata["feature_names"])

        self._mean = np.asarray(self.metadata["scaler"]["mean"], dtype=float)
        self._scale = np.asarray(self.metadata["scaler"]["scale"], dtype=float)
        self._centers = np.asarray(self.metadata["centroids_scaled"], dtype=float)
        self.loaded_from = "joblib"
        try:
            import joblib

            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # version-mismatch warnings are handled by the check below
                scaler = joblib.load(self.artifact_dir / "scaler.joblib")
                model = joblib.load(self.artifact_dir / "persona_model.joblib")
            self._mean = np.asarray(scaler.mean_, dtype=float)
            self._scale = np.asarray(scaler.scale_, dtype=float)
            self._centers = np.asarray(model.cluster_centers_, dtype=float)
        except Exception as exc:  # noqa: BLE001 - fall back to the plain-number copy in metadata.json
            self.loaded_from = "metadata"
            logger.warning("Loaded persona model %s from metadata.json (%s)", self.version, exc.__class__.__name__)

        if self._centers.shape[1] != len(self.feature_names) or self._mean.shape[0] != len(self.feature_names):
            raise PredictorError("Model artifacts don't match the recorded feature list.")

    @property
    def n_clusters(self) -> int:
        return int(self._centers.shape[0])

    def _vector(self, features: Mapping[str, float]) -> np.ndarray:
        missing = [f for f in self.feature_names if f not in features]
        if missing:
            raise ValueError(f"Missing features: {missing}")
        values = np.array([float(features[f]) for f in self.feature_names], dtype=float)
        if not np.all(np.isfinite(values)):
            raise ValueError("Features must be finite numbers.")
        return values

    def predict(self, features: Mapping[str, float]) -> PredictionOutput:
        """Assign the nearest centroid. Same arithmetic as StandardScaler.transform + KMeans.predict."""
        scaled = (self._vector(features) - self._mean) / self._scale
        distances = np.linalg.norm(self._centers - scaled, axis=1)
        order = np.argsort(distances)
        d1 = float(distances[order[0]])
        d2 = float(distances[order[1]]) if len(order) > 1 else math.inf
        certainty = 1.0 if d2 == 0 or math.isinf(d2) else max(0.0, min(1.0, 1.0 - d1 / d2))
        return PredictionOutput(cluster_id=int(order[0]), certainty=round(certainty, 4),
                                distance=round(d1, 4), distances=tuple(round(float(d), 4) for d in distances))


@lru_cache(maxsize=4)
def load_predictor(artifact_dir: str) -> PersonaPredictor:
    """Cached per artifact folder; activating another version simply loads a different folder."""
    return PersonaPredictor(artifact_dir)
