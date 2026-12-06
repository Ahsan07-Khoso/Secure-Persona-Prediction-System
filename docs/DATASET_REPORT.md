# Dataset Report

Generated 2026-09-25 19:23 UTC by `ml_models/inspect_dataset.py` with profile `customer_personality`. Regenerate it rather than editing it by hand.

## 1. File

| Property | Value |
|---|---|
| File | `marketing_campaign.csv` |
| SHA-256 | `cd0affa36b1b981e80ba0e27767e9b3ab723f7a3dba948f722af81abc6b990ea` |
| Records | 2240 |
| Columns | 29 |
| Reference year for age | 2014 |

## 2. Columns

| Column | Type | Non-null | Missing | Unique | Min | Max | Used by profile |
|---|---|---|---|---|---|---|---|
| `ID` | numeric | 2240 | 0 | 2240 | 0 | 11191 | yes |
| `Year_Birth` | numeric | 2240 | 0 | 59 | 1893 | 1996 | yes |
| `Education` | text | 2240 | 0 | 5 | — | — |  |
| `Marital_Status` | text | 2240 | 0 | 8 | — | — |  |
| `Income` | numeric | 2216 | 24 | 1974 | 1,730.00 | 666,666.00 | yes |
| `Kidhome` | numeric | 2240 | 0 | 3 | 0 | 2 |  |
| `Teenhome` | numeric | 2240 | 0 | 3 | 0 | 2 |  |
| `Dt_Customer` | text | 2240 | 0 | 663 | — | — | yes |
| `Recency` | numeric | 2240 | 0 | 100 | 0 | 99 |  |
| `MntWines` | numeric | 2240 | 0 | 776 | 0 | 1493 | yes |
| `MntFruits` | numeric | 2240 | 0 | 158 | 0 | 199 | yes |
| `MntMeatProducts` | numeric | 2240 | 0 | 558 | 0 | 1725 | yes |
| `MntFishProducts` | numeric | 2240 | 0 | 182 | 0 | 259 | yes |
| `MntSweetProducts` | numeric | 2240 | 0 | 177 | 0 | 263 | yes |
| `MntGoldProds` | numeric | 2240 | 0 | 213 | 0 | 362 | yes |
| `NumDealsPurchases` | numeric | 2240 | 0 | 15 | 0 | 15 |  |
| `NumWebPurchases` | numeric | 2240 | 0 | 15 | 0 | 27 | yes |
| `NumCatalogPurchases` | numeric | 2240 | 0 | 14 | 0 | 28 | yes |
| `NumStorePurchases` | numeric | 2240 | 0 | 14 | 0 | 13 | yes |
| `NumWebVisitsMonth` | numeric | 2240 | 0 | 16 | 0 | 20 |  |
| `AcceptedCmp3` | numeric | 2240 | 0 | 2 | 0 | 1 |  |
| `AcceptedCmp4` | numeric | 2240 | 0 | 2 | 0 | 1 |  |
| `AcceptedCmp5` | numeric | 2240 | 0 | 2 | 0 | 1 |  |
| `AcceptedCmp1` | numeric | 2240 | 0 | 2 | 0 | 1 |  |
| `AcceptedCmp2` | numeric | 2240 | 0 | 2 | 0 | 1 |  |
| `Complain` | numeric | 2240 | 0 | 2 | 0 | 1 |  |
| `Z_CostContact` | numeric | 2240 | 0 | 1 | 3 | 3 |  |
| `Z_Revenue` | numeric | 2240 | 0 | 1 | 11 | 11 |  |
| `Response` | numeric | 2240 | 0 | 2 | 0 | 1 |  |

Constant (zero-variance) columns: `Z_CostContact`, `Z_Revenue`.

`Education` values — Graduation: 1127, PhD: 486, Master: 370, 2n Cycle: 203, Basic: 54.
`Marital_Status` values — Married: 864, Together: 580, Single: 480, Divorced: 232, Widow: 77, Alone: 3, Absurd: 2, YOLO: 2.
`Dt_Customer` values — 663 distinct values.

## 3. Cleaning

| Step | Rule | Before | After | Removed |
|---|---|---|---|---|
| exact_duplicates | identical rows | 2240 | 2240 | 0 |
| duplicate_customers | identical in every column except 'ID' | 2240 | 2058 | 182 |
| missing_Income | 'Income' missing -> drop row | 2058 | 2034 | 24 |
| negative_values | negative amount or count | 2034 | 2034 | 0 |
| consistency:deal_purchases_within_channel_purchases | Discounted purchases are a subset of channel purchases, so they cannot exceed the channel total. | 2034 | 2031 | 3 |
| consistency:spending_requires_purchases | A customer with recorded spending must have at least one recorded purchase. | 2031 | 2027 | 4 |
| valid_range:age | age must satisfy [18, 100] | 2027 | 2024 | 3 |
| valid_range:income | income must satisfy {'min_exclusive': 0} | 2024 | 2024 | 0 |
| outliers:income | IQR rule k=3.0: outside [-62717.75, 166857.75] | 2024 | 2023 | 1 |

**2240 records loaded, 2023 used for training (217 removed, 9.7%).**


## 4. Derived features (after cleaning)

| Feature | Origin | Mean | Std | Min | Median | Max |
|---|---|---|---|---|---|---|
| `age` | derived | 45.10 | 11.66 | 18.00 | 44.00 | 74.00 |
| `income` | original | 52,059.19 | 21,251.20 | 2,447.00 | 51,537.00 | 162,397.00 |
| `total_spend` | derived | 609.84 | 603.21 | 8.00 | 401.00 | 2,525.00 |
| `activity_frequency` | derived | 12.61 | 7.16 | 1.00 | 12.00 | 32.00 |
| `spending_score` | derived | 50.50 | 28.60 | 1.02 | 50.60 | 99.98 |

## 5. Correlation between clustering features (Pearson)

| | age | income | spending_score | activity_frequency |
|---|---|---|---|---|
| **age** | 1.00 | 0.20 | 0.16 | 0.18 |
| **income** | 0.20 | 1.00 | 0.82 | 0.75 |
| **spending_score** | 0.16 | 0.82 | 1.00 | 0.89 |
| **activity_frequency** | 0.18 | 0.75 | 0.89 | 1.00 |
