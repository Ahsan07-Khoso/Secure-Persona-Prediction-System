"""
Tests for the profile-driven preprocessing layer. Small hand-written fixtures test each rule;
one test runs the real Kaggle file if it is present (skipped otherwise).
"""
import json
from pathlib import Path

import pandas as pd
import pytest

from ml_models.preprocess import (
    DatasetError, load_profile, percentile_score, prepare_training_data, read_dataset, validate_profile,
)

REAL_FILE = Path(__file__).resolve().parents[1] / "data" / "raw" / "marketing_campaign.csv"
KAGGLE_COLUMNS = [
    "ID", "Year_Birth", "Education", "Marital_Status", "Income", "Kidhome", "Teenhome", "Dt_Customer",
    "Recency", "MntWines", "MntFruits", "MntMeatProducts", "MntFishProducts", "MntSweetProducts",
    "MntGoldProds", "NumDealsPurchases", "NumWebPurchases", "NumCatalogPurchases", "NumStorePurchases",
    "NumWebVisitsMonth", "AcceptedCmp3", "AcceptedCmp4", "AcceptedCmp5", "AcceptedCmp1", "AcceptedCmp2",
    "Complain", "Z_CostContact", "Z_Revenue", "Response",
]


def _row(i, birth=1970, income=50000.0, mnt=10, web=1, cat=1, store=1, deals=0, date="01-01-2014"):
    r = {c: 0 for c in KAGGLE_COLUMNS}
    r.update(ID=i, Year_Birth=birth, Education="Graduation", Marital_Status="Single", Income=income,
             Dt_Customer=date, MntWines=mnt, NumWebPurchases=web, NumCatalogPurchases=cat,
             NumStorePurchases=store, NumDealsPurchases=deals, Z_CostContact=3, Z_Revenue=11)
    return r


def _write(tmp_path, rows, sep="\t"):
    path = tmp_path / "data.csv"
    pd.DataFrame(rows).to_csv(path, sep=sep, index=False)
    return path


@pytest.fixture
def profile():
    return load_profile("customer_personality")


def _base_rows(n=20):
    # varied, valid customers so IQR bounds are meaningful
    return [_row(i, birth=1950 + i, income=30000 + 1000 * i, mnt=10 * (i + 1), web=i % 5 + 1) for i in range(n)]


def test_tab_and_comma_files_are_both_accepted(tmp_path, profile):
    for sep in ["\t", ","]:
        prepared = prepare_training_data(_write(tmp_path, _base_rows(), sep), profile)
        assert len(prepared.X) == 20


def test_pdf_disguised_as_csv_is_rejected(tmp_path, profile):
    path = tmp_path / "fake.csv"
    path.write_bytes(b"%PDF-1.4\n...")
    with pytest.raises(DatasetError, match="PDF"):
        read_dataset(path, profile)


def test_missing_required_column_fails_fast(tmp_path, profile):
    rows = [{k: v for k, v in r.items() if k != "Income"} for r in _base_rows()]
    with pytest.raises(DatasetError, match="Income"):
        read_dataset(_write(tmp_path, rows), profile)


def test_duplicate_customer_with_new_id_is_removed(tmp_path, profile):
    rows = _base_rows()
    rows.append({**rows[0], "ID": 999})
    prepared = prepare_training_data(_write(tmp_path, rows), profile)
    assert len(prepared.X) == 20
    step = next(s for s in prepared.report.steps if s["step"] == "duplicate_customers")
    assert step["removed"] == 1


def test_missing_income_row_dropped_not_imputed(tmp_path, profile):
    rows = _base_rows()
    rows[3]["Income"] = None
    prepared = prepare_training_data(_write(tmp_path, rows), profile)
    assert len(prepared.X) == 19 and prepared.X["income"].notna().all()


def test_impossible_age_removed(tmp_path, profile):
    rows = _base_rows()
    rows[0]["Year_Birth"] = 1893  # age 121 in 2014
    prepared = prepare_training_data(_write(tmp_path, rows), profile)
    assert prepared.X["age"].max() <= 100 and len(prepared.X) == 19


def test_inconsistent_purchase_records_removed(tmp_path, profile):
    rows = _base_rows()
    rows[1].update(NumDealsPurchases=15)                                   # deals > channel purchases
    rows[2].update(NumWebPurchases=0, NumCatalogPurchases=0, NumStorePurchases=0)  # spend but no purchases
    prepared = prepare_training_data(_write(tmp_path, rows), profile)
    assert len(prepared.X) == 18


def test_extreme_income_outlier_removed_but_normal_high_income_kept(tmp_path, profile):
    rows = _base_rows()
    rows.append(_row(500, income=666666))
    prepared = prepare_training_data(_write(tmp_path, rows), profile)
    assert 666666 not in prepared.X["income"].values
    assert prepared.X["income"].max() == 49000  # the highest normal income survives


def test_age_uses_dataset_reference_year_not_today(tmp_path, profile):
    prepared = prepare_training_data(_write(tmp_path, _base_rows()), profile)
    assert prepared.metadata["reference_year"] == 2014
    assert prepared.features["age"].min() == 2014 - 1969


def test_derived_features_match_their_definitions(tmp_path, profile):
    prepared = prepare_training_data(_write(tmp_path, _base_rows()), profile)
    f = prepared.features
    assert (f["activity_frequency"] == [(i % 5 + 1) + 2 for i in range(20)]).all()
    assert f["spending_score"].min() == 1 and f["spending_score"].max() == 100
    assert f["spending_score"].is_monotonic_increasing  # spend increases with i in the fixture


def test_gender_never_used_for_clustering(profile):
    assert "gender" not in profile["clustering_features"]
    assert "gender" not in load_profile("canonical")["clustering_features"]


def test_percentile_score_ties_share_a_score():
    s = percentile_score(pd.Series([5, 5, 10]))
    assert s.iloc[0] == s.iloc[1] and s.iloc[2] == 100


def test_profile_cannot_request_arbitrary_operations(profile):
    bad = json.loads(json.dumps(profile))
    bad["features"]["age"]["op"] = "eval"
    with pytest.raises(DatasetError, match="not allowed"):
        validate_profile(bad)


def test_canonical_profile_supports_a_future_dataset(tmp_path):
    rows = [{"age": 20 + i, "gender": "FEMALE", "income": 20000 + 500 * i,
             "spending_score": 1 + i * 4, "activity_frequency": i} for i in range(20)]
    prepared = prepare_training_data(_write(tmp_path, rows, ","), load_profile("canonical"))
    assert list(prepared.X.columns) == ["age", "income", "spending_score", "activity_frequency"]
    assert "gender" in prepared.features.columns  # stored, not clustered


@pytest.mark.skipif(not REAL_FILE.exists(), reason="Kaggle dataset not placed in data/raw/")
def test_real_kaggle_file_has_documented_columns_and_cleans(profile):
    raw = read_dataset(REAL_FILE, profile)
    assert list(raw.columns) == KAGGLE_COLUMNS
    prepared = prepare_training_data(REAL_FILE, profile)
    assert prepared.X.notna().all().all()
    assert 0 < len(prepared.X) <= len(raw)
