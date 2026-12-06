"""
Train the K-Means persona model (docs/ML_DATA_SPEC.md §7–9).

Pipeline: dataset profile -> cleaning & feature derivation (preprocess.py) -> StandardScaler ->
k sweep (inertia for the elbow method, silhouette score) -> final K-Means -> cluster analysis in
original units -> default persona labels -> versioned artifacts.

This module has no Django dependency. `manage.py train_persona_model` wraps it and also registers
the result in the database.

    python -m ml_models.train_persona_model --data ml_models/data/raw/marketing_campaign.csv
"""
from __future__ import annotations

import argparse
import json
import platform
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, davies_bouldin_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from .preprocess import PreparedData, load_profile, prepare_training_data

SAVED_MODELS_DIR = Path(__file__).resolve().parent / "saved_models"

# Personas are named from the cluster's ACTUAL mean spending score (1-100 percentile scale), not
# from its rank, so a label never claims "moderate" for a group that spends like the top tier.
SPENDING_BANDS = [(40.0, "Low Spender"), (65.0, "Moderate Spender"), (101.0, "High Spender")]
BAND_COLORS = {
    "Low Spender": ["#f59e0b", "#d97706", "#b45309"],
    "Moderate Spender": ["#3b82f6", "#1d4ed8", "#1e40af"],
    "High Spender": ["#10b981", "#047857", "#065f46"],
}
AGE_WORDS = {2: ["Younger", "Older"], 3: ["Younger", "Middle-aged", "Older"]}


@dataclass
class TrainingResult:
    version: str
    artifact_dir: Path
    metadata: dict[str, Any]
    labels: list[dict[str, Any]]


# ----------------------------------------------------------------------------- evaluation
def sweep_k(X_scaled: np.ndarray, k_range: range, random_state: int, n_init: int) -> list[dict[str, float]]:
    """Fit K-Means for each k and record inertia (elbow method) and silhouette score."""
    results = []
    for k in k_range:
        model = KMeans(n_clusters=k, n_init=n_init, random_state=random_state).fit(X_scaled)
        results.append({
            "k": k,
            "inertia": float(model.inertia_),
            "silhouette": float(silhouette_score(X_scaled, model.labels_)),
            "davies_bouldin": float(davies_bouldin_score(X_scaled, model.labels_)),
        })
    return results


def elbow_k(sweep: list[dict[str, float]]) -> int:
    """
    Elbow = the k where the inertia curve bends most sharply, measured as the largest distance
    from the straight line joining the first and last points of the normalised curve.
    """
    ks = np.array([r["k"] for r in sweep], dtype=float)
    inertia = np.array([r["inertia"] for r in sweep], dtype=float)
    x = (ks - ks.min()) / (ks.max() - ks.min())
    y = (inertia - inertia.min()) / (inertia.max() - inertia.min())
    # distance of each point from the line (0,1)->(1,0): |x + y - 1| / sqrt(2)
    distance = np.abs(x + y - 1) / np.sqrt(2)
    return int(ks[int(np.argmax(distance))])


def choose_k(sweep: list[dict[str, float]], strategy: str | int) -> tuple[int, dict[str, int]]:
    candidates = {
        "silhouette": int(max(sweep, key=lambda r: r["silhouette"])["k"]),
        "elbow": elbow_k(sweep),
    }
    if isinstance(strategy, int):
        return strategy, candidates
    if strategy not in candidates:
        raise ValueError(f"Unknown k_selection '{strategy}'. Use 'silhouette', 'elbow' or an integer.")
    return candidates[strategy], candidates


# ----------------------------------------------------------------------------- labelling
def _slug(text: str) -> str:
    return "_".join(text.lower().replace("-", " ").split())


def spending_band(score: float) -> str:
    return next(name for limit, name in SPENDING_BANDS if score < limit)


def default_labels(profile_df: pd.DataFrame) -> list[dict[str, Any]]:
    """
    Name each cluster by the band its mean spending score falls in (Low < 40 <= Moderate < 65 <= High).
    Clusters sharing a band are distinguished by mean age (Younger/Older, or numbered if there are
    more than three). Names are only defaults: they live in the database and admins can rename them.
    """
    bands: dict[str, list[int]] = {}
    for cluster_id, row in profile_df.iterrows():
        bands.setdefault(spending_band(row["spending_score"]), []).append(int(cluster_id))

    labels = []
    for band, members in bands.items():
        members.sort(key=lambda c: profile_df.loc[c, "age"])
        words = AGE_WORDS.get(len(members))
        for i, cluster_id in enumerate(members):
            row = profile_df.loc[cluster_id]
            suffix = "" if len(members) == 1 else f" ({words[i]})" if words else f" ({i + 1})"
            name = band + suffix
            labels.append({
                "cluster_id": cluster_id,
                "label": name,
                "key": _slug(name.replace("(", "").replace(")", "")),
                "color": BAND_COLORS[band][i % len(BAND_COLORS[band])],
                "description": (
                    f"Typical customer: about {row['age']:.0f} years old, income {row['income']:,.0f}, "
                    f"spending score {row['spending_score']:.0f}/100, {row['activity_frequency']:.0f} purchases. "
                    f"{row['share'] * 100:.0f}% of training customers."
                ),
            })
    order = {name: i for i, (_, name) in enumerate(SPENDING_BANDS)}
    labels.sort(key=lambda l: (order[spending_band(profile_df.loc[l["cluster_id"], "spending_score"])],
                               profile_df.loc[l["cluster_id"], "age"]))
    return labels


# ----------------------------------------------------------------------------- plots
def save_plots(sweep: list[dict[str, float]], chosen_k: int, out_dir: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ks = [r["k"] for r in sweep]
    for metric, ylabel, filename, title in [
        ("inertia", "Inertia (within-cluster sum of squares)", "elbow.png", "Elbow method"),
        ("silhouette", "Silhouette score", "silhouette.png", "Silhouette score by k"),
    ]:
        fig, ax = plt.subplots(figsize=(7, 4.2), dpi=120)
        values = [r[metric] for r in sweep]
        ax.plot(ks, values, marker="o", color="#2563eb", linewidth=2.5)
        ax.axvline(chosen_k, color="#ef4444", linestyle="--", linewidth=1.5, label=f"chosen k = {chosen_k}")
        ax.set_xlabel("Number of clusters (k)")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.set_xticks(ks)
        ax.grid(True, linestyle="--", alpha=0.5)
        ax.legend()
        fig.tight_layout()
        fig.savefig(out_dir / filename)
        plt.close(fig)


# ----------------------------------------------------------------------------- main
def next_version(dataset_sha: str, root: Path = SAVED_MODELS_DIR) -> str:
    existing = [p.name for p in root.glob("v*-*") if p.is_dir()] if root.exists() else []
    numbers = [int(name.split("-")[0][1:]) for name in existing if name.split("-")[0][1:].isdigit()]
    n = max(numbers, default=0) + 1
    return f"v{n}-{datetime.now(timezone.utc):%Y%m%d}-{dataset_sha[:8]}"


def train(data_path: str | Path, profile_name: str = "customer_personality", k: int | None = None,
          out_root: Path = SAVED_MODELS_DIR) -> TrainingResult:
    profile = load_profile(profile_name)
    cfg = profile.get("training", {})
    random_state = int(cfg.get("random_state", 42))
    n_init = int(cfg.get("n_init", 10))
    k_lo, k_hi = cfg.get("k_range", [2, 10])

    prepared: PreparedData = prepare_training_data(data_path, profile)
    features = list(prepared.X.columns)
    scaler = StandardScaler().fit(prepared.X.values)
    X_scaled = scaler.transform(prepared.X.values)

    sweep = sweep_k(X_scaled, range(k_lo, k_hi + 1), random_state, n_init)
    chosen_k, candidates = choose_k(sweep, k if k is not None else cfg.get("k_selection", "silhouette"))

    model = KMeans(n_clusters=chosen_k, n_init=n_init, random_state=random_state).fit(X_scaled)
    assignments = model.labels_
    sil = float(silhouette_score(X_scaled, assignments))
    dbi = float(davies_bouldin_score(X_scaled, assignments))

    # Cluster analysis in original units: centroids = mean of the members' real values.
    frame = prepared.X.copy()
    frame["cluster"] = assignments
    profile_df = frame.groupby("cluster")[features].mean()
    profile_df["size"] = frame.groupby("cluster").size()
    profile_df["share"] = profile_df["size"] / len(frame)
    labels = default_labels(profile_df)

    # Stability: refit with other random seeds; an adjusted Rand index of 1.0 means identical clusters.
    stability = {
        str(seed): float(adjusted_rand_score(
            assignments, KMeans(n_clusters=chosen_k, n_init=n_init, random_state=seed).fit(X_scaled).labels_))
        for seed in (1, 7, 99, 2024)
    }

    # Sensitivity check promised in ML_DATA_SPEC.md §4.4: how separable are clusters without
    # activity_frequency (which is strongly correlated with spending)?
    sensitivity = {}
    if "activity_frequency" in features and len(features) > 2:
        keep = [i for i, f in enumerate(features) if f != "activity_frequency"]
        X_reduced = StandardScaler().fit_transform(prepared.X.values[:, keep])
        reduced = KMeans(n_clusters=chosen_k, n_init=n_init, random_state=random_state).fit(X_reduced)
        sensitivity = {
            "without_activity_frequency": {
                "features": [features[i] for i in keep],
                "silhouette": float(silhouette_score(X_reduced, reduced.labels_)),
            }
        }

    version = next_version(prepared.metadata["dataset_sha256"], out_root)
    out_dir = out_root / version
    out_dir.mkdir(parents=True, exist_ok=False)

    joblib.dump(model, out_dir / "persona_model.joblib")
    joblib.dump(scaler, out_dir / "scaler.joblib")
    save_plots(sweep, chosen_k, out_dir)
    profile_df.round(4).to_csv(out_dir / "cluster_profile.csv", index_label="cluster_id")
    (out_dir / "preprocessing_report.json").write_text(json.dumps(prepared.report.to_dict(), indent=2))

    metadata = {
        "version": version,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "algorithm": "kmeans",
        "profile_id": profile["profile_id"],
        "dataset_sha256": prepared.metadata["dataset_sha256"],
        "reference_year": prepared.metadata["reference_year"],
        "feature_names": features,
        "feature_origins": {f: prepared.metadata["feature_origins"].get(f) for f in features},
        "rows_loaded": prepared.metadata["rows_loaded"],
        "trained_rows": int(len(prepared.X)),
        "random_state": random_state,
        "n_init": n_init,
        "k_selection": {"strategy": k if k is not None else cfg.get("k_selection", "silhouette"),
                        "candidates": candidates, "chosen_k": chosen_k},
        "k_sweep": sweep,
        "evaluation": {"silhouette": sil, "davies_bouldin": dbi, "inertia": float(model.inertia_)},
        "sensitivity": sensitivity,
        "stability_adjusted_rand_index": stability,
        "cluster_sizes": {int(c): int(s) for c, s in profile_df["size"].items()},
        "default_labels": labels,
        # Plain-number copies of the fitted parameters. predict_persona.py can rebuild the model
        # from these if the joblib files can't be loaded by a different scikit-learn version.
        "scaler": {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist()},
        "centroids_scaled": model.cluster_centers_.tolist(),
        "percentile_reference_quantiles": prepared.metadata["percentile_reference_quantiles"],
        "environment": {"python": platform.python_version(), "scikit_learn": sklearn.__version__,
                        "numpy": np.__version__, "pandas": pd.__version__},
    }
    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2))
    return TrainingResult(version=version, artifact_dir=out_dir, metadata=metadata, labels=labels)


def print_summary(result: TrainingResult) -> None:
    m = result.metadata
    print(f"Model version: {result.version}")
    print(f"Training rows: {m['trained_rows']} of {m['rows_loaded']} loaded")
    print("  k   inertia     silhouette  davies-bouldin")
    for r in m["k_sweep"]:
        mark = "  <- chosen" if r["k"] == m["k_selection"]["chosen_k"] else ""
        print(f"  {r['k']:<3} {r['inertia']:<11.1f} {r['silhouette']:<11.4f} {r['davies_bouldin']:.4f}{mark}")
    print(f"Candidates: {m['k_selection']['candidates']}; strategy: {m['k_selection']['strategy']}")
    print(f"Silhouette: {m['evaluation']['silhouette']:.4f}  Davies-Bouldin: {m['evaluation']['davies_bouldin']:.4f}")
    print(f"Stability (adjusted Rand index vs other seeds): {m['stability_adjusted_rand_index']}")
    for s in m["sensitivity"].values():
        print(f"Sensitivity (without activity_frequency): silhouette {s['silhouette']:.4f}")
    for label in result.labels:
        print(f"  cluster {label['cluster_id']}: {label['label']} — {label['description']}")
    print(f"Artifacts: {result.artifact_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the K-Means persona model.")
    parser.add_argument("--data", required=True)
    parser.add_argument("--profile", default="customer_personality")
    parser.add_argument("--k", type=int, help="Force the number of clusters (overrides the profile's k_selection).")
    args = parser.parse_args()
    print_summary(train(args.data, args.profile, args.k))


if __name__ == "__main__":
    main()
