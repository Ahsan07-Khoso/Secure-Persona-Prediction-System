# ML Data Specification — Persona Segmentation

Status: **dataset verified; preprocessing and training implemented. Model `v1` trained with k = 5.
Results, the choice of k and the personas are in [`ML_MODEL_REPORT.md`](ML_MODEL_REPORT.md).** Column names, counts and cleaning results below were checked against the real
file. The authoritative, regenerated numbers are in [`DATASET_REPORT.md`](DATASET_REPORT.md), produced
by `python -m ml_models.inspect_dataset`.

---

## 1. Where the dataset goes

| Item | Value |
|---|---|
| Dataset | *Customer Personality Analysis* (Kaggle, by Akash Patel) |
| Expected filename | `marketing_campaign.csv` |
| Location | `backend/ml_models/data/raw/marketing_campaign.csv` |
| Format | Tab-separated text despite the `.csv` extension (verified). The loader auto-detects tab vs comma and rejects PDFs saved as `.csv`. |
| Verified file | 2,240 records × 29 columns, 220,188 bytes, SHA-256 `cd0affa36b1b981e80ba0e27767e9b3ab723f7a3dba948f722af81abc6b990ea` |
| Git | `data/raw/*.csv` is git-ignored. Record the Kaggle licence shown on the dataset page in your thesis. |

Do not rename or edit the columns. The dataset profile (Section 5) handles the mapping.

---

## 2. Columns (verified against the file)

| Column | Meaning | Used? |
|---|---|---|
| `ID` | Customer identifier | Duplicate detection only |
| `Year_Birth` | Birth year | → **age** (derived) |
| `Education` | Education level | No |
| `Marital_Status` | Marital status | No |
| `Income` | Yearly household income | → **income** (original) |
| `Kidhome`, `Teenhome` | Children / teenagers in household | No |
| `Dt_Customer` | Enrolment date, `dd-mm-yyyy`, 30-07-2012 to 29-06-2014 | Reference year for age (2014) |
| `Recency` | Days since last purchase | No (optional extra feature) |
| `MntWines`, `MntFruits`, `MntMeatProducts`, `MntFishProducts`, `MntSweetProducts`, `MntGoldProds` | Amount spent per category in the last 2 years | → **spending_score** (derived) |
| `NumDealsPurchases` | Purchases made with a discount | No (see 4.4) |
| `NumWebPurchases`, `NumCatalogPurchases`, `NumStorePurchases` | Purchases by channel | → **activity_frequency** (derived) |
| `NumWebVisitsMonth` | Website visits in the last month | No (see 4.4) |
| `AcceptedCmp1`–`AcceptedCmp5`, `Response` | Campaign responses (0/1) | No |
| `Complain` | Complained in last 2 years (0/1) | No |
| `Z_CostContact`, `Z_Revenue` | Constant columns | No (zero variance) |

**Important: the dataset has no gender column.** This fits Decision D4, where gender is excluded from
clustering. Gender is still collected at registration and on the prediction form and is stored in
MySQL (`User.gender`, `Prediction.gender`). It is reported alongside clusters for users of *this*
system, but the model is never trained on it.

---

## 3. Feature mapping: original vs derived

| FYP feature | Type | Source | Formula |
|---|---|---|---|
| `age` | **Derived** | `Year_Birth`, `Dt_Customer` | `reference_year − Year_Birth` |
| `income` | **Original** | `Income` | used as-is |
| `total_spend` | **Derived (intermediate, not clustered)** | 6 × `Mnt*` | sum of the six columns |
| `spending_score` | **Derived** | `total_spend` | percentile score 1–100 (4.3) |
| `activity_frequency` | **Derived** | 3 × `Num*Purchases` | `NumWebPurchases + NumCatalogPurchases + NumStorePurchases` |
| `gender` | **Not in dataset** | — | collected from users, stored, not clustered |

Clustering features (default): `age, income, spending_score, activity_frequency`.

---

## 4. Derivations explained

### 4.1 Age
`age = reference_year − Year_Birth`. The reference year is **the latest year in `Dt_Customer`**,
which approximates when the data was collected. It is not the current year. Using 2026 would add
about 12 years to every customer and misrepresent them. The chosen reference year is saved in
`metadata.json`.

### 4.2 Income
Used as recorded. **Unit caveat:** the model learns income in the dataset's currency units. The
prediction form therefore labels the field "Annual income (same units as training data)". If a
future approved dataset uses PKR, it needs its own profile and a retrained model. Mixing units
would make predictions meaningless.

### 4.3 Spending score
The FYP brief expects a 1–100 "spending score", but this dataset records raw amounts. We define:

```
total_spend    = MntWines + MntFruits + MntMeatProducts + MntFishProducts + MntSweetProducts + MntGoldProds
spending_score = 1 + 99 × (rank(total_spend) − 1) / (n − 1)   # rank among the n cleaned customers; ties share the average rank
```

The lowest spender scores 1 and the highest 100. A score of 80 means the customer spends more than about 80% of the reference population. Percentile
ranks are bounded, unit-free and robust to extreme spenders. The quantiles are saved with the model
version, so a raw spend amount can later be converted to the same score.

### 4.4 Activity frequency
`activity_frequency = NumWebPurchases + NumCatalogPurchases + NumStorePurchases`, the total number of
purchase transactions across channels. Two columns are deliberately excluded:

- `NumDealsPurchases` counts purchases *made with a discount*. It is interpreted as a subset of the
  channel purchases, so adding it would double-count.
- `NumWebVisitsMonth` counts visits per *month*, while the purchase counts cover the whole
  observation period. Adding quantities with different time bases is invalid.

**Measured on the cleaned data:** activity frequency correlates strongly with spending score
(r = 0.89) and income (r = 0.75), and spending score with income (r = 0.82). Age is only weakly related
to the others (r ≈ 0.2). In practice, three of the four features largely describe one axis of
"purchasing power", so K-Means will mainly separate customers along that axis and by age. This is a
property of the data, not a defect, but it must be stated in the thesis. In Phase 8, the
silhouette score will also be computed without `activity_frequency` as a sensitivity check. The main
model keeps all four features, as the brief requires.

---

## 5. Dataset independence: dataset profiles

The pipeline never refers to Kaggle column names in code. A **dataset profile** (JSON in
`backend/ml_models/configs/dataset_profiles/`) declares:

- how to read the file (separator detection),
- the required columns,
- how each canonical feature is built,
- validation ranges,
- cleaning options,
- training options.

Derivations use a small allow-list of named operations: `column`, `sum`, `years_since`,
`percentile_score`. Nothing is evaluated as code, so a profile file cannot execute arbitrary Python.

| Profile | Purpose |
|---|---|
| `customer_personality.json` | This Kaggle dataset |
| `canonical.json` | Any future dataset whose CSV already has `age, gender, income, spending_score, activity_frequency` columns. It needs no derivations; gender is read and stored but still excluded from clustering. |

To adopt a supervisor-approved dataset: write a profile, then run
`manage.py train_persona_model --profile <name> --data <file>`. No Python changes are needed. If a
required column is missing, the run fails fast with a clear error.

---

## 6. Cleaning pipeline (in this order)

Every step writes counts to `preprocessing_report.json`. Rows are never silently lost.

| Step | Rule (default, configurable) | Rationale |
|---|---|---|
| 1. Schema check | All required columns present; numeric columns coerced to numbers; unparseable values → missing | Fail fast on the wrong file |
| 2. Exact duplicates | Drop identical rows | Pure duplication |
| 3. Duplicate customers | Drop rows identical in **every column except `ID`**, keeping the first | Same person entered twice under different IDs. Counting them twice would bias the centroids. |
| 4. Missing values | `Income` missing → **drop row** (alternative: `median`) | Median imputation creates an artificial stack of identical incomes that K-Means treats as a real pattern. Dropping a small share is more honest. |
| 5a. Invalid records | any negative spend or purchase count → drop | Impossible values |
| 5b. Inconsistent records | discounted purchases greater than all channel purchases combined; **or** spending recorded with zero purchases → drop | The record contradicts itself, so at least one field is wrong and we cannot tell which |
| 5c. Valid ranges | age outside **18–100**; income ≤ 0 → drop | Birth years 1893, 1899 and 1900 give ages over 100 in 2014 |
| 6. Outliers | **IQR rule on income, k = 3.0** (beyond Q3 + 3·IQR or below Q1 − 3·IQR) → drop | Only *extreme* outliers are removed; normal high earners stay. Spending score needs no treatment because percentiles are bounded. |
| 7. Derive features | Section 4, computed on the cleaned rows | Percentiles describe the cleaned population |
| 8. Scaling | `StandardScaler` fitted on the final training matrix and saved | K-Means uses Euclidean distance; unscaled income (tens of thousands) would outweigh age (tens) |

---

## 7. Training and evaluation

1. For k = 2…10: fit `KMeans(n_init=10, random_state=42)`, record **inertia** and **silhouette score**.
2. Save `elbow.png` (inertia vs k) and `silhouette.png` (silhouette vs k).
3. Choose k according to the profile's `k_selection`. This profile uses `"elbow"`; the reasons are
   in ML_MODEL_REPORT.md §2. The options are:
   - `"silhouette"`: highest silhouette
   - `"elbow"`: largest second difference of inertia
   - a fixed integer, or `--k` on the command line

   All three candidates are recorded, so the choice is visible and can be defended.
4. Fit the final model. Save cluster sizes and centroids in **original units** (`cluster_profile.csv`).
5. Report the silhouette score (range −1 to 1) and the Davies–Bouldin index. **No accuracy is reported:
   there are no ground-truth labels.**

---

## 8. Assignment certainty (not a probability)

For an input *x*, let d₁ and d₂ be the distances (in scaled space) to the nearest and second-nearest
centroids:

```
assignment_certainty = 1 − d₁ / d₂        # 0 = on the boundary between two clusters, → 1 = at the centroid
```

It measures how clearly *x* belongs to its cluster relative to the nearest alternative. It is **not**
a probability and **not** a measure of model accuracy. The UI labels it "Assignment certainty".

---

## 9. Persona labels and versioning

**Labels.** The model outputs integer cluster IDs only. After training, default labels are proposed
from each cluster's actual mean spending score. Below 40 is Low, 40–65 is Moderate, and 65 or more
is High. Clusters that fall in the same band are told apart by age.

Labels are written to the `PersonaLabel` table as `(model_version, cluster_id, key, label, description,
color)`. The admin can rename them in the UI without touching ML code or retraining.

**Versioning.** Each training run produces an immutable folder:

```
ml_models/saved_models/<version>/            # version = v<N>-<YYYYMMDD>-<first 8 chars of data SHA-256>
├── persona_model.joblib        # fitted KMeans
├── scaler.joblib               # fitted StandardScaler
├── metadata.json               # profile, feature order, reference year, spend quantiles,
│                               # dataset SHA-256, row counts, k sweep, chosen k, silhouette,
│                               # Davies–Bouldin, sklearn/numpy/pandas versions, random_state, timestamp
├── preprocessing_report.json   # rows removed at each cleaning step and why
├── cluster_profile.csv
├── elbow.png
└── silhouette.png
```

A `ModelVersion` row points to the folder. Exactly one version is active. Every `Prediction` stores
the version that produced it, so old predictions remain explainable after retraining.

---

## 10. Results of cleaning the real file

From `DATASET_REPORT.md` (regenerate it; don't edit by hand):

| Step | Removed | Remaining |
|---|---|---|
| Loaded | — | 2,240 |
| Exact duplicate rows | 0 | 2,240 |
| Same customer under a different ID | 182 | 2,058 |
| Missing income | 24 | 2,034 |
| Negative values | 0 | 2,034 |
| Discounted purchases exceed channel purchases | 3 | 2,031 |
| Spending recorded with zero purchases | 4 | 2,027 |
| Age outside 18–100 | 3 | 2,024 |
| Extreme income outlier (3×IQR; the 666,666 value) | 1 | **2,023** |

In total 217 records (9.7%) are removed; most are the 182 duplicate customers. Ages in the training
set range from 18 to 74 as of 2014.
