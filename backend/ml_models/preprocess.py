"""
Profile-driven data loading, cleaning and feature derivation for persona segmentation.

Nothing here refers to a specific dataset's column names. Every dataset-specific detail
(columns, derivations, cleaning thresholds) comes from a JSON *dataset profile* in
ml_models/configs/dataset_profiles/. See docs/ML_DATA_SPEC.md.

Pipeline order (each step is recorded in a CleaningReport):
  1. read file (tab/comma auto-detected) and check required columns
  2. coerce numeric columns (unparseable -> missing)
  3. drop exact duplicates, then duplicates ignoring the ID column
  4. handle missing values per column (drop | median)
  5. drop negative counts/amounts and logically inconsistent records
  6. derive base features (age, income, sums)
  7. drop records outside valid ranges
  8. remove (or clip) extreme outliers with the IQR rule
  9. derive percentile-based features on the final population

This module deliberately has no Django dependency, so it can be run and tested on its own.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ALLOWED_OPS = {"column", "sum", "years_since", "percentile_score"}
ALLOWED_CHECKS = {"lte_sum", "if_positive_then_positive"}
PROFILES_DIR = Path(__file__).resolve().parent / "configs" / "dataset_profiles"


class DatasetError(ValueError):
    """Raised when a file or profile cannot be used. The message is safe to show to an admin."""


# ----------------------------------------------------------------------------- profiles
def load_profile(name_or_path: str | Path) -> dict[str, Any]:
    """Load a profile by name (e.g. 'customer_personality') or by path, and validate it."""
    path = Path(name_or_path)
    if not path.suffix:
        path = PROFILES_DIR / f"{name_or_path}.json"
    if not path.exists():
        raise DatasetError(f"Dataset profile not found: {path.name}")
    profile = json.loads(path.read_text(encoding="utf-8"))
    validate_profile(profile)
    return profile


def validate_profile(profile: dict[str, Any]) -> None:
    features = profile.get("features", {})
    for name, spec in features.items():
        if spec.get("op") not in ALLOWED_OPS:
            raise DatasetError(f"Feature '{name}': operation '{spec.get('op')}' is not allowed.")
        if spec["op"] == "percentile_score" and spec.get("of") not in features:
            raise DatasetError(f"Feature '{name}': percentile source '{spec.get('of')}' is not a defined feature.")
    for check in profile.get("cleaning", {}).get("consistency_checks", []):
        if check.get("check") not in ALLOWED_CHECKS:
            raise DatasetError(f"Consistency check '{check.get('name')}' uses an unknown check type.")
    missing = set(profile.get("clustering_features", [])) - set(features)
    if missing:
        raise DatasetError(f"Clustering features not defined in profile: {sorted(missing)}")


# ----------------------------------------------------------------------------- reading
def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def detect_separator(path: str | Path) -> str:
    with open(path, "rb") as fh:
        head = fh.read(4)
        fh.seek(0)
        first_line = fh.readline().decode("utf-8", errors="replace")
    if head.startswith(b"%PDF"):
        raise DatasetError("This file is a PDF, not a delimited text file. Download the original CSV.")
    return "\t" if first_line.count("\t") > first_line.count(",") else ","


def read_dataset(path: str | Path, profile: dict[str, Any]) -> pd.DataFrame:
    sep = profile.get("read_options", {}).get("separator", "auto")
    sep = detect_separator(path) if sep == "auto" else sep
    df = pd.read_csv(path, sep=sep)
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in profile["required_columns"] if c not in df.columns]
    if missing:
        raise DatasetError(f"Required columns missing from dataset: {missing}")
    return df


# ----------------------------------------------------------------------------- report
@dataclass
class CleaningReport:
    rows_loaded: int
    steps: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def record(self, step: str, rule: str, before: int, after: int) -> None:
        self.steps.append({"step": step, "rule": rule, "rows_before": before,
                           "rows_after": after, "removed": before - after})

    @property
    def rows_final(self) -> int:
        return self.steps[-1]["rows_after"] if self.steps else self.rows_loaded

    def to_dict(self) -> dict[str, Any]:
        return {"rows_loaded": self.rows_loaded, "rows_final": self.rows_final,
                "steps": self.steps, "notes": self.notes}


@dataclass
class PreparedData:
    features: pd.DataFrame        # all canonical features (incl. intermediate ones)
    X: pd.DataFrame               # clustering features only, in profile order
    report: CleaningReport
    metadata: dict[str, Any]


# ----------------------------------------------------------------------------- helpers
def _reference_year(df: pd.DataFrame, profile: dict[str, Any]) -> int | None:
    spec = profile.get("reference_year")
    if not spec:
        return None
    if spec["strategy"] != "max_year_of_column":
        raise DatasetError(f"Unknown reference_year strategy '{spec['strategy']}'.")
    dates = pd.to_datetime(df[spec["column"]], format=spec.get("date_format"), errors="coerce")
    if dates.notna().sum() == 0:
        raise DatasetError(f"No parseable dates in '{spec['column']}'.")
    return int(dates.dt.year.max())


def _derive_base_features(df: pd.DataFrame, profile: dict[str, Any], reference_year: int | None) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for name, spec in profile["features"].items():
        op = spec["op"]
        if op == "column":
            if spec["column"] not in df.columns:
                if spec.get("optional"):
                    continue
                raise DatasetError(f"Column '{spec['column']}' for feature '{name}' is missing.")
            out[name] = df[spec["column"]]
        elif op == "sum":
            out[name] = df[spec["columns"]].sum(axis=1)
        elif op == "years_since":
            if reference_year is None:
                raise DatasetError(f"Feature '{name}' needs a reference_year in the profile.")
            out[name] = reference_year - df[spec["column"]]
        # percentile_score is computed after cleaning, on the final population
    return out


def _range_mask(series: pd.Series, rule: Any) -> pd.Series:
    if isinstance(rule, list):
        return series.between(rule[0], rule[1])
    mask = pd.Series(True, index=series.index)
    if "min_exclusive" in rule:
        mask &= series > rule["min_exclusive"]
    if "min" in rule:
        mask &= series >= rule["min"]
    if "max" in rule:
        mask &= series <= rule["max"]
    return mask


def percentile_score(values: pd.Series, low: float = 1.0, high: float = 100.0) -> pd.Series:
    """Map values to [low, high] by rank: lowest -> low, highest -> high, ties share the average rank."""
    n = len(values)
    if n < 2:
        return pd.Series(high, index=values.index)
    ranks = values.rank(method="average")
    return low + (high - low) * (ranks - 1) / (n - 1)


# ----------------------------------------------------------------------------- main entry
def prepare_training_data(path: str | Path, profile: dict[str, Any]) -> PreparedData:
    df = read_dataset(path, profile)
    cleaning = profile.get("cleaning", {})
    report = CleaningReport(rows_loaded=len(df))

    # 2. numeric coercion (does not drop rows; bad values become missing and are handled below)
    for col in profile.get("numeric_columns", []):
        before_na = int(df[col].isna().sum())
        df[col] = pd.to_numeric(df[col], errors="coerce")
        coerced = int(df[col].isna().sum()) - before_na
        if coerced:
            report.notes.append(f"{coerced} non-numeric value(s) in '{col}' treated as missing.")

    # 3. duplicates
    if cleaning.get("drop_exact_duplicates", True):
        n = len(df)
        df = df.drop_duplicates()
        report.record("exact_duplicates", "identical rows", n, len(df))
    id_col = profile.get("id_column")
    if id_col and cleaning.get("drop_duplicates_ignoring_id"):
        n = len(df)
        df = df[~df.drop(columns=[id_col]).duplicated(keep="first")]
        report.record("duplicate_customers", f"identical in every column except '{id_col}'", n, len(df))

    # 4. missing values
    for col, strategy in cleaning.get("missing_values", {}).items():
        n = len(df)
        if strategy == "drop":
            df = df[df[col].notna()]
            report.record(f"missing_{col}", f"'{col}' missing -> drop row", n, len(df))
        elif strategy == "median":
            fill = float(df[col].median())
            filled = int(df[col].isna().sum())
            df = df.assign(**{col: df[col].fillna(fill)})
            report.notes.append(f"{filled} missing '{col}' value(s) filled with median {fill}.")
        else:
            raise DatasetError(f"Unknown missing-value strategy '{strategy}' for '{col}'.")
    remaining = [c for c in profile.get("numeric_columns", []) if df[c].isna().any()]
    if remaining:
        n = len(df)
        df = df.dropna(subset=remaining)
        report.record("missing_other", f"missing values in {remaining}", n, len(df))

    # 5. invalid and inconsistent records
    neg_cols = cleaning.get("non_negative_columns", [])
    if neg_cols:
        n = len(df)
        df = df[(df[neg_cols] >= 0).all(axis=1)]
        report.record("negative_values", "negative amount or count", n, len(df))
    for check in cleaning.get("consistency_checks", []):
        n = len(df)
        if check["check"] == "lte_sum":
            ok = df[check["column"]] <= df[check["sum_of"]].sum(axis=1)
        else:  # if_positive_then_positive
            ok = ~((df[check["if_sum"]].sum(axis=1) > 0) & (df[check["then_sum"]].sum(axis=1) <= 0))
        df = df[ok]
        report.record(f"consistency:{check['name']}", check.get("reason", check["check"]), n, len(df))

    # 6-7. base features and valid ranges
    reference_year = _reference_year(df, profile)
    feats = _derive_base_features(df, profile, reference_year)
    for fname, rule in cleaning.get("valid_ranges", {}).items():
        if fname not in feats:
            continue
        n = len(feats)
        feats = feats[_range_mask(feats[fname], rule)]
        report.record(f"valid_range:{fname}", f"{fname} must satisfy {rule}", n, len(feats))

    # 8. outliers (bounds computed on the data that survived the previous steps)
    outlier_bounds: dict[str, list[float]] = {}
    out_cfg = cleaning.get("outliers")
    if out_cfg:
        if out_cfg.get("method") != "iqr":
            raise DatasetError("Only the 'iqr' outlier method is supported.")
        k = float(out_cfg.get("k", 3.0))
        for fname in out_cfg.get("columns", []):
            q1, q3 = feats[fname].quantile([0.25, 0.75])
            lo, hi = q1 - k * (q3 - q1), q3 + k * (q3 - q1)
            outlier_bounds[fname] = [float(lo), float(hi)]
            n = len(feats)
            if out_cfg.get("action", "drop") == "clip":
                clipped = int(((feats[fname] < lo) | (feats[fname] > hi)).sum())
                feats[fname] = feats[fname].clip(lo, hi)
                report.notes.append(f"{clipped} '{fname}' value(s) clipped to [{lo:.2f}, {hi:.2f}].")
            else:
                feats = feats[feats[fname].between(lo, hi)]
                report.record(f"outliers:{fname}", f"IQR rule k={k}: outside [{lo:.2f}, {hi:.2f}]", n, len(feats))

    # 9. percentile features on the final population
    percentile_reference: dict[str, list[float]] = {}
    for name, spec in profile["features"].items():
        if spec["op"] == "percentile_score":
            low, high = spec.get("range", [1, 100])
            feats[name] = percentile_score(feats[spec["of"]], low, high)
            percentile_reference[name] = [float(v) for v in np.quantile(feats[spec["of"]], np.linspace(0, 1, 101))]

    if len(feats) == 0:
        raise DatasetError("No records remain after cleaning; check the profile thresholds.")

    X = feats[profile["clustering_features"]].astype(float)
    metadata = {
        "profile_id": profile["profile_id"],
        "dataset_sha256": file_sha256(path),
        "reference_year": reference_year,
        "clustering_features": list(profile["clustering_features"]),
        "feature_origins": {n: s.get("origin", "original") for n, s in profile["features"].items()},
        "outlier_bounds": outlier_bounds,
        "percentile_reference_quantiles": percentile_reference,
        "rows_loaded": report.rows_loaded,
        "rows_used": len(X),
    }
    return PreparedData(features=feats, X=X, report=report, metadata=metadata)
