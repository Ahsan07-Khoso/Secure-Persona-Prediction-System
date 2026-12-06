# ML Model Report — Persona Segmentation

Model version **`v1-20260925-cd0affa3`**. Every number below comes from
`backend/ml_models/saved_models/v1-20260925-cd0affa3/metadata.json` and `cluster_profile.csv`, produced by
`python manage.py train_persona_model`. Rerunning training on the same file with the same settings
reproduces them (`random_state = 42`).

## 1. Setup

| Item | Value |
|---|---|
| Dataset | Kaggle *Customer Personality Analysis*, SHA-256 `cd0affa36b1b981e…` |
| Records | 2,240 loaded, **2,023 used** after cleaning (see DATASET_REPORT.md) |
| Features | `age` (derived), `income` (original), `spending_score` (derived), `activity_frequency` (derived) |
| Scaling | StandardScaler (zero mean, unit variance per feature) |
| Algorithm | K-Means, `n_init = 10`, `random_state = 42` |
| Evaluated k | 2–10 |
| Environment | scikit-learn 1.8.0, numpy 2.4.4, pandas 3.0.2 |

## 2. Choosing k

| k | Inertia | Silhouette (higher is better) | Davies–Bouldin (lower is better) | |
|---|---|---|---|---|
| 2 | 3,762.4 | 0.4529 | 0.8604 | best silhouette |
| 3 | 2,956.2 | 0.3785 | 1.0934 | |
| 4 | 2,338.5 | 0.3172 | 1.1714 | |
| 5 | 1,982.0 | 0.3262 | 1.0245 | **chosen (elbow)** |
| 6 | 1,791.5 | 0.2988 | 1.0383 | |
| 7 | 1,635.7 | 0.2852 | 1.1267 | |
| 8 | 1,507.1 | 0.2616 | 1.1866 | |
| 9 | 1,421.5 | 0.2624 | 1.1731 | |
| 10 | 1,341.6 | 0.2550 | 1.2010 | |

![Elbow method](figures/elbow.png)
![Silhouette score](figures/silhouette.png)

**The two methods disagree.** The silhouette score is highest at k = 2.
The elbow (the point of greatest bend in the inertia curve) is at k = 5.

**Decision: k = 5.**

- **Why not k = 2.** It splits customers into two halves along a single
  axis. Income, spending score and activity frequency are strongly correlated (r = 0.75–0.89), so
  that split is "low spenders vs high spenders" and nothing more. It separates well, but it says
  little.
- **What k = 5 gives.** Five personas that are clearly different, including a genuine
  moderate-spending group. The low and high tiers each split by age.
- **Why not k = 3**, the brief's example of Low/Moderate/High. It does **not** produce a moderate
  group on this data. Its third cluster is a second high-spending group that differs only by age
  (silhouette 0.379).

**How good is the clustering?** At k = 5:

- Silhouette is **0.326**.
- Davies–Bouldin is **1.024**.

A silhouette between 0.26 and 0.50 is conventionally read as a *weak but real* structure
(Kaufman & Rousseeuw). That is an honest description of customer data, whose segments overlap
rather than forming separate islands. **Clustering has no ground-truth labels, so no accuracy is
reported.**

**Is it stable?** The adjusted Rand index against re-runs with four other random seeds is 1.00, 1.00, 1.00, 1.00.
A value of 1.0 means the identical clustering is found every time.

**Sensitivity check.** Without `activity_frequency`, the silhouette at the same k is
0.344, compared with 0.326 with it. Removing that correlated feature changes
separation only slightly, so the choice of features doesn't drive the result.

The elbow on this data is gentle rather than sharp. The chosen k is the point of maximum
curvature, computed as the largest distance from the line joining the ends of the normalised
curve, not a visual guess.

## 3. Personas (k = 5)

Centroids are the mean real values of each cluster's customers. Ages are as of 2014,
the dataset's reference year.

| Persona (default name) | Cluster | Customers | Age | Income | Spending score | Purchases |
|---|---|---|---|---|---|---|
| Low Spender (Younger) | 1 | 549 (27%) | 36 | 29,891 | 20 | 5 |
| Low Spender (Older) | 3 | 329 (16%) | 56 | 40,052 | 28 | 7 |
| Moderate Spender | 2 | 338 (17%) | 42 | 51,366 | 53 | 14 |
| High Spender (Younger) | 0 | 375 (19%) | 37 | 75,317 | 82 | 20 |
| High Spender (Older) | 4 | 432 (21%) | 58 | 69,729 | 77 | 19 |

**How personas are named.** Names come from the cluster's *actual* mean spending score: below 40 is
Low, 40–65 is Moderate, and 65 or more is High. Clusters in the same band are told apart by age.
The names are stored in the `PersonaLabel` table, and an administrator can rename them in the
Persona Models page without retraining.

## 4. Prediction and assignment certainty

A new customer is scaled with the saved scaler and assigned to the nearest centroid. The response
includes the **assignment certainty** = 1 − d₁/d₂, where d₁ and d₂ are the distances to the nearest
and second-nearest centroids:

- 1.0 means the customer sits exactly on a persona's centre.
- Values near 0 mean the customer is on the boundary between two personas.

This is a geometric confidence measure. **It is not a probability.**

The model is loaded once per server process and never retrained per request. The predictor was
verified to agree with scikit-learn's own `predict` on all 2,023 training records.
It can also rebuild the model from the plain numbers in `metadata.json` if a different
scikit-learn version can't load the `.joblib` files.

## 5. Limitations

- **Income units.** Income is in the dataset's currency. Predictions for incomes in another
  currency are not meaningful without retraining on suitable data.
- **Data age.** The data describes one retailer's customers around 2012–2014. Personas describe that
  population, not customers in general.
- **Overlapping segments.** The segments overlap (silhouette 0.33), so customers
  near a boundary can reasonably belong to either neighbour. The certainty score makes this visible
  for each prediction.
- **Gender** is stored with predictions but not used, because the dataset has no gender column
  (Decision D4).

## 6. Reproducing or changing the model

```
python manage.py train_persona_model                 # uses the profile's k_selection (elbow)
python manage.py train_persona_model --k 3 --activate  # force a different k
python manage.py register_persona_model              # register the shipped version after `migrate`
```
Each run creates a new, immutable version folder. Past predictions keep the version that produced
them.
