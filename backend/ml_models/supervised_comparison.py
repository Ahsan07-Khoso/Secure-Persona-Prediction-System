"""
Supervised comparison (completes the Part-I "Random Forest / Decision Tree" objective).

The dataset has no persona labels, so supervised models can't be trained on it directly. Instead:

1. K-Means (unsupervised) discovers the personas - that is the production model.
2. Each customer gets its K-Means persona as a label.
3. Decision Tree, Random Forest and Logistic Regression classifiers - and Linear Regression, which the
   NevonProjects specification lists for "predicting cluster assignments" - are trained on 80% of
   customers and tested on the held-out 20% (stratified), with 5-fold cross-validation on top.

Why Linear Regression is included even though it scores lowest: the specification names it, and the
comparison shows *why* it is the wrong tool here. Cluster numbers are categories, not quantities
(persona 3 is not "three times" persona 1), so a regression line through them can only round to the
nearest number. Logistic Regression is the correct linear model for categories and does far better.

What this measures: how well a supervised model can learn and reproduce the persona boundaries.
High accuracy means the personas are well defined and learnable; it is NOT an accuracy against
real-world ground truth (none exists). The tree also produces readable if/then rules that
explain each persona, and the Random Forest ranks which features matter most.

Usage:  python manage.py compare_supervised_models   (writes supervised_comparison.json + plots
        into the active model's folder; shown on the Persona Models page).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.tree import DecisionTreeClassifier, export_text

from .predict_persona import PersonaPredictor
from .preprocess import load_profile, prepare_training_data

RANDOM_STATE = 42
REPORT_NAME = "supervised_comparison.json"


class RoundedLinearRegression(BaseEstimator, ClassifierMixin):
    """Linear Regression on the cluster number, rounded to the nearest valid cluster (the spec's method)."""

    def fit(self, X, y):
        self.classes_ = np.unique(y)
        self.model_ = make_pipeline(StandardScaler(), LinearRegression()).fit(X, y.astype(float))
        return self

    def predict(self, X):
        raw = self.model_.predict(X)
        return self.classes_[np.abs(raw[:, None] - self.classes_[None, :]).argmin(axis=1)]


def _labels(predictor: PersonaPredictor, X: pd.DataFrame) -> np.ndarray:
    return np.array([predictor.predict(dict(zip(X.columns, row))).cluster_id for row in X.to_numpy()])


def _evaluate(name: str, model, X_train, X_test, y_train, y_test, X_all, y_all, class_ids) -> dict[str, Any]:
    start = time.perf_counter()
    model.fit(X_train, y_train)
    train_ms = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    predicted = model.predict(X_test)
    predict_us = (time.perf_counter() - start) * 1e6 / max(len(X_test), 1)
    precision, recall, f1, support = precision_recall_fscore_support(y_test, predicted, labels=class_ids, zero_division=0)
    macro = precision_recall_fscore_support(y_test, predicted, average="macro", zero_division=0)
    cv = cross_val_score(clone(model), X_all, y_all,
                         cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE), scoring="accuracy")
    return {
        "name": name,
        "accuracy": round(float(accuracy_score(y_test, predicted)), 4),
        "precision_macro": round(float(macro[0]), 4),
        "recall_macro": round(float(macro[1]), 4),
        "f1_macro": round(float(macro[2]), 4),
        "cv_accuracy_mean": round(float(cv.mean()), 4),
        "cv_accuracy_std": round(float(cv.std()), 4),
        "train_ms": round(train_ms, 1),
        "predict_us_per_row": round(predict_us, 2),
        "per_class": [{"cluster_id": int(c), "precision": round(float(p), 4), "recall": round(float(r), 4),
                       "f1": round(float(f), 4), "support": int(s)}
                      for c, p, r, f, s in zip(class_ids, precision, recall, f1, support)],
        "confusion_matrix": confusion_matrix(y_test, predicted, labels=class_ids).tolist(),
    }


def compare(artifact_dir: str | Path, data_path: str | Path, profile_name: str = "customer_personality",
            write: bool = True) -> dict[str, Any]:
    artifact_dir = Path(artifact_dir)
    predictor = PersonaPredictor(artifact_dir)
    prepared = prepare_training_data(data_path, load_profile(profile_name))
    X = prepared.X[predictor.feature_names]
    y = _labels(predictor, X)
    class_ids = sorted(int(c) for c in np.unique(y))
    names = {int(lbl["cluster_id"]): lbl["label"] for lbl in predictor.metadata.get("default_labels", [])}

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=RANDOM_STATE)
    models = [
        ("Majority-class baseline", DummyClassifier(strategy="most_frequent")),
        ("Decision Tree", DecisionTreeClassifier(random_state=RANDOM_STATE)),
        ("Decision Tree (depth 4, explainable)", DecisionTreeClassifier(max_depth=4, random_state=RANDOM_STATE)),
        ("Random Forest", RandomForestClassifier(n_estimators=200, random_state=RANDOM_STATE, n_jobs=-1)),
        ("Logistic Regression", make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))),
        ("Linear Regression (rounded)", RoundedLinearRegression()),
    ]
    results = [_evaluate(n, m, X_train, X_test, y_train, y_test, X, y, class_ids) for n, m in models]

    fitted = dict(models)
    forest = fitted["Random Forest"]
    shallow = fitted["Decision Tree (depth 4, explainable)"]
    full_tree = fitted["Decision Tree"]
    importances = sorted(({"feature": f, "importance": round(float(i), 4)}
                          for f, i in zip(predictor.feature_names, forest.feature_importances_)),
                         key=lambda d: d["importance"], reverse=True)
    rules = export_text(shallow, feature_names=list(predictor.feature_names), decimals=1)
    for cid, label in names.items():
        rules = rules.replace(f"class: {cid}\n", f"class: {cid} ({label})\n")

    best = max(results[1:], key=lambda r: (r["f1_macro"], r["cv_accuracy_mean"]))
    report = {
        "model_version": predictor.version,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": int(len(X)), "train_rows": int(len(X_train)), "test_rows": int(len(X_test)),
        "split": "stratified 80/20, random_state=42; plus 5-fold stratified cross-validation",
        "label_source": "K-Means persona assignments (no ground-truth labels exist in the dataset)",
        "classes": [{"cluster_id": c, "label": names.get(c, f"Cluster {c}"), "count": int((y == c).sum())} for c in class_ids],
        "feature_names": predictor.feature_names,
        "models": results,
        "best_model": best["name"],
        "feature_importance_random_forest": importances,
        "decision_tree_depth": int(full_tree.get_depth()),
        "decision_tree_leaves": int(full_tree.get_n_leaves()),
        "explainable_rules": rules,
        "interpretation": (
            "The supervised models reproduce the K-Means personas on unseen customers, which shows the personas are "
            "well-separated and learnable. This is agreement with K-Means, not accuracy against real-world truth. "
            "K-Means stays the production model; the depth-4 tree provides human-readable rules that explain it. "
            "Logistic Regression is the most accurate because K-Means splits the scaled feature space with straight "
            "boundaries (each customer goes to the nearest centre, i.e. Voronoi cells), which a linear classifier on "
            "the same scaled features can reproduce almost exactly. Linear Regression (listed in the project "
            "specification) treats cluster numbers as quantities and is the weakest model."
        ),
    }
    if write:
        (artifact_dir / REPORT_NAME).write_text(json.dumps(report, indent=2))
        _save_plots(report, artifact_dir)
    return report


def _save_plots(report: dict[str, Any], out_dir: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    models = [m for m in report["models"] if "baseline" not in m["name"]]
    fig, ax = plt.subplots(figsize=(9.6, 5.2), dpi=110)
    metrics = ["accuracy", "precision_macro", "recall_macro", "f1_macro", "cv_accuracy_mean"]
    width = 0.8 / len(models)
    for i, m in enumerate(models):
        ax.bar(np.arange(len(metrics)) + i * width, [m[k] for k in metrics], width, label=m["name"])
    ax.set_xticks(np.arange(len(metrics)) + width * (len(models) - 1) / 2)
    ax.set_xticklabels(["Accuracy", "Precision", "Recall", "F1", "CV accuracy"])
    ax.set_ylim(0.0, 1.0)
    ax.set_title("Supervised models reproducing the K-Means personas (test set)")
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "supervised_comparison.png")
    plt.close(fig)

    forest = next(m for m in report["models"] if m["name"] == "Random Forest")
    labels = [c["label"] for c in report["classes"]]
    fig, ax = plt.subplots(figsize=(6.6, 5.4), dpi=110)
    matrix = np.array(forest["confusion_matrix"])
    ax.imshow(matrix, cmap="Blues")
    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=35, ha="right", fontsize=8)
    ax.set_yticklabels(labels, fontsize=8)
    for (r, c), v in np.ndenumerate(matrix):
        ax.text(c, r, str(v), ha="center", va="center", color="white" if v > matrix.max() / 2 else "black")
    ax.set_xlabel("Predicted by Random Forest")
    ax.set_ylabel("K-Means persona")
    ax.set_title("Random Forest confusion matrix (test set)")
    fig.tight_layout()
    fig.savefig(out_dir / "rf_confusion_matrix.png")
    plt.close(fig)
