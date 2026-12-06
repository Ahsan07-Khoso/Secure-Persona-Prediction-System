"""
Generate a Markdown report describing a dataset and what the cleaning pipeline does to it.

Usage (from backend/):
    python -m ml_models.inspect_dataset --data ml_models/data/raw/marketing_campaign.csv \
        --profile customer_personality --out ../docs/DATASET_REPORT.md

Every number in the report is computed from the file; nothing is typed in by hand.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .preprocess import file_sha256, load_profile, prepare_training_data, read_dataset


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def _column_table(df: pd.DataFrame, profile: dict) -> str:
    used = set(profile["required_columns"])
    rows = ["| Column | Type | Non-null | Missing | Unique | Min | Max | Used by profile |",
            "|---|---|---|---|---|---|---|---|"]
    for col in df.columns:
        s = df[col]
        numeric = pd.api.types.is_numeric_dtype(s)
        rows.append(
            f"| `{col}` | {'numeric' if numeric else 'text'} | {s.notna().sum()} | {s.isna().sum()} | "
            f"{s.nunique()} | {_fmt(s.min()) if numeric else '—'} | {_fmt(s.max()) if numeric else '—'} | "
            f"{'yes' if col in used else ''} |"
        )
    return "\n".join(rows)


def build_report(data: Path, profile_name: str) -> str:
    profile = load_profile(profile_name)
    raw = read_dataset(data, profile)
    prepared = prepare_training_data(data, profile)
    rep = prepared.report
    feats = prepared.features
    meta = prepared.metadata

    constant = [c for c in raw.columns if raw[c].nunique(dropna=False) == 1]
    text_cols = [c for c in raw.columns if not pd.api.types.is_numeric_dtype(raw[c])]

    lines = [
        "# Dataset Report",
        "",
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC by `ml_models/inspect_dataset.py` "
        f"with profile `{profile['profile_id']}`. Regenerate it rather than editing it by hand.",
        "",
        "## 1. File",
        "",
        "| Property | Value |", "|---|---|",
        f"| File | `{data.name}` |",
        f"| SHA-256 | `{file_sha256(data)}` |",
        f"| Records | {len(raw)} |",
        f"| Columns | {raw.shape[1]} |",
        f"| Reference year for age | {meta['reference_year']} |",
        "",
        "## 2. Columns",
        "",
        _column_table(raw, profile),
        "",
        f"Constant (zero-variance) columns: {', '.join(f'`{c}`' for c in constant) or 'none'}.",
        "",
    ]
    for c in text_cols:
        counts = ", ".join(f"{k}: {v}" for k, v in raw[c].value_counts().items()) if raw[c].nunique() <= 12 else f"{raw[c].nunique()} distinct values"
        lines.append(f"`{c}` values — {counts}.")
    lines += [
        "",
        "## 3. Cleaning",
        "",
        "| Step | Rule | Before | After | Removed |", "|---|---|---|---|---|",
    ]
    for s in rep.steps:
        lines.append(f"| {s['step']} | {s['rule']} | {s['rows_before']} | {s['rows_after']} | {s['removed']} |")
    lines += [
        "",
        f"**{rep.rows_loaded} records loaded, {rep.rows_final} used for training "
        f"({rep.rows_loaded - rep.rows_final} removed, {100 * (rep.rows_loaded - rep.rows_final) / rep.rows_loaded:.1f}%).**",
        "",
    ]
    lines += [f"- {n}" for n in rep.notes]
    lines += [
        "",
        "## 4. Derived features (after cleaning)",
        "",
        "| Feature | Origin | Mean | Std | Min | Median | Max |", "|---|---|---|---|---|---|---|",
    ]
    for name in feats.columns:
        s = feats[name].astype(float)
        lines.append(f"| `{name}` | {meta['feature_origins'].get(name, 'original')} | {s.mean():,.2f} | "
                     f"{s.std():,.2f} | {s.min():,.2f} | {s.median():,.2f} | {s.max():,.2f} |")
    corr = prepared.X.corr()
    lines += ["", "## 5. Correlation between clustering features (Pearson)", "",
              "| | " + " | ".join(corr.columns) + " |", "|---" * (len(corr.columns) + 1) + "|"]
    for idx, row in corr.iterrows():
        lines.append(f"| **{idx}** | " + " | ".join(f"{v:.2f}" for v in row) + " |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--profile", default="customer_personality")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = build_report(args.data, args.profile)
    if args.out:
        args.out.write_text(report, encoding="utf-8")
        print(f"Report written to {args.out}")
    else:
        print(report)


if __name__ == "__main__":
    main()
