"""Supervised comparison on the real dataset (no database needed; ~10 s)."""
from pathlib import Path

import pytest

from ml_models.supervised_comparison import compare

ROOT = Path(__file__).resolve().parents[1]
MODEL = next(iter(sorted((ROOT / "saved_models").glob("v*"))), None)
DATA = ROOT / "data" / "raw" / "marketing_campaign.csv"


@pytest.mark.skipif(MODEL is None or not DATA.exists(), reason="shipped model or dataset missing")
def test_supervised_models_learn_the_personas_far_above_baseline():
    report = compare(MODEL, DATA, write=False)
    by_name = {m["name"]: m for m in report["models"]}
    baseline = by_name["Majority-class baseline"]["accuracy"]
    assert report["rows"] == report["train_rows"] + report["test_rows"]
    assert by_name["Random Forest"]["accuracy"] > 0.9 > baseline + 0.5
    assert by_name["Decision Tree"]["f1_macro"] > 0.85
    assert sum(c["count"] for c in report["classes"]) == report["rows"]
    assert {f["feature"] for f in report["feature_importance_random_forest"]} == set(report["feature_names"])
    assert "class:" in report["explainable_rules"]
    # K-Means cells are linear in the scaled space, so Logistic Regression reproduces them best,
    # while Linear Regression on cluster numbers (the specification's method) is far weaker.
    assert by_name["Logistic Regression"]["accuracy"] > 0.95
    assert by_name["Linear Regression (rounded)"]["accuracy"] < by_name["Logistic Regression"]["accuracy"] - 0.3
    assert report["best_model"] == "Logistic Regression"
