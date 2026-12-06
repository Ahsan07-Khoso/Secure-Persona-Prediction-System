"""Training and inference (no Django needed). The real-data tests skip if the Kaggle file is absent."""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from ml_models.predict_persona import PersonaPredictor, PredictorError
from ml_models.preprocess import load_profile, prepare_training_data
from ml_models.train_persona_model import choose_k, default_labels, elbow_k, spending_band, train

REAL_FILE = Path(__file__).resolve().parents[1] / "data" / "raw" / "marketing_campaign.csv"
needs_data = pytest.mark.skipif(not REAL_FILE.exists(), reason="Kaggle dataset not placed in data/raw/")


def test_elbow_finds_the_bend():
    sweep = [{"k": k, "inertia": v} for k, v in zip(range(2, 9), [1000, 500, 250, 220, 200, 190, 185])]
    assert elbow_k(sweep) == 4


def test_choose_k_reports_both_candidates():
    sweep = [{"k": 2, "inertia": 100, "silhouette": 0.5}, {"k": 3, "inertia": 40, "silhouette": 0.4},
             {"k": 4, "inertia": 30, "silhouette": 0.3}]
    k, candidates = choose_k(sweep, "silhouette")
    assert k == 2 and candidates == {"silhouette": 2, "elbow": 3}
    assert choose_k(sweep, 4)[0] == 4


def test_spending_bands():
    assert [spending_band(s) for s in (10, 39.9, 40, 64.9, 65, 100)] == [
        "Low Spender", "Low Spender", "Moderate Spender", "Moderate Spender", "High Spender", "High Spender"]


def test_labels_reflect_actual_spending_not_rank():
    # Two high-spending clusters differing by age must NOT be called "Moderate".
    profile = pd.DataFrame({"age": [42, 58, 38], "income": [34000, 64000, 70000], "spending_score": [24, 69, 76],
                            "activity_frequency": [6, 17, 19], "share": [0.46, 0.28, 0.26]}, index=[0, 1, 2])
    labels = {l["cluster_id"]: l for l in default_labels(profile)}
    assert labels[0]["label"] == "Low Spender"
    assert labels[1]["label"] == "High Spender (Older)" and labels[2]["label"] == "High Spender (Younger)"
    assert len({l["key"] for l in labels.values()}) == 3


def _write_meta(folder: Path, centers):
    meta = {"version": "v-test", "feature_names": ["a", "b"], "scaler": {"mean": [0, 0], "scale": [1, 1]},
            "centroids_scaled": centers}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "metadata.json").write_text(json.dumps(meta))


def test_certainty_is_one_at_a_centroid_and_near_zero_on_the_boundary(tmp_path):
    _write_meta(tmp_path, [[0, 0], [2, 0]])
    p = PersonaPredictor(tmp_path)
    assert p.loaded_from == "metadata"
    at_centre = p.predict({"a": 0, "b": 0})
    assert at_centre.cluster_id == 0 and at_centre.certainty == 1.0
    boundary = p.predict({"a": 0.999, "b": 0})
    assert boundary.certainty < 0.01


def test_predictor_rejects_bad_input(tmp_path):
    _write_meta(tmp_path, [[0, 0], [2, 0]])
    p = PersonaPredictor(tmp_path)
    with pytest.raises(ValueError):
        p.predict({"a": 1})
    with pytest.raises(ValueError):
        p.predict({"a": float("nan"), "b": 0})


def test_missing_artifacts_raise_predictor_error(tmp_path):
    with pytest.raises(PredictorError):
        PersonaPredictor(tmp_path)


@needs_data
def test_training_on_real_data_produces_versioned_artifacts(tmp_path):
    result = train(REAL_FILE, k=3, out_root=tmp_path)
    folder = result.artifact_dir
    for name in ["persona_model.joblib", "scaler.joblib", "metadata.json", "preprocessing_report.json",
                 "cluster_profile.csv", "elbow.png", "silhouette.png"]:
        assert (folder / name).exists(), name
    meta = json.loads((folder / "metadata.json").read_text())
    assert [r["k"] for r in meta["k_sweep"]] == list(range(2, 11))
    assert meta["k_selection"]["chosen_k"] == 3
    assert -1 <= meta["evaluation"]["silhouette"] <= 1
    assert "accuracy" not in json.dumps(meta).lower()  # clustering has no accuracy
    assert all(v > 0.95 for v in meta["stability_adjusted_rand_index"].values())
    assert result.version.startswith("v1-")
    assert train(REAL_FILE, k=3, out_root=tmp_path).version.startswith("v2-")  # versions never overwrite


@needs_data
def test_predictor_matches_scikit_learn_on_training_rows(tmp_path):
    result = train(REAL_FILE, k=5, out_root=tmp_path)
    X = prepare_training_data(REAL_FILE, load_profile("customer_personality")).X
    model = joblib.load(result.artifact_dir / "persona_model.joblib")
    scaler = joblib.load(result.artifact_dir / "scaler.joblib")
    expected = model.predict(scaler.transform(X.values))
    predictor = PersonaPredictor(result.artifact_dir)
    assert predictor.loaded_from == "joblib"
    ours = np.array([predictor.predict(dict(zip(X.columns, row))).cluster_id for row in X.values[:500]])
    assert (ours == expected[:500]).all()
