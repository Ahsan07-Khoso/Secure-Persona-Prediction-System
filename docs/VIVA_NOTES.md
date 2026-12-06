# Viva Notes

Short answers to the questions examiners are likely to ask. They are for understanding and
rehearsal. Write the thesis chapters in your own words.

## The 13 questions from the brief

**Why React?** It builds the UI from reusable components (tables, badges, forms), so 15 pages share
one design system. The virtual DOM makes updates efficient for live dashboards, and the ecosystem
provides routing (React Router) and charts (Recharts). TypeScript adds compile-time checks that the
UI uses the API's data shapes correctly.

**Why Django?** It is batteries-included and secure by default: a hashed-password auth system, an
ORM that parameterises SQL (preventing SQL injection), migrations, and built-in protection against
clickjacking and other common attacks. Python also lets the ML code (scikit-learn) live in the
same backend.

**Why a REST API?** It separates the frontend from the backend. Each resource (predictions, files,
alerts) has predictable URLs and HTTP methods, responses are stateless and cacheable, and the same
API could serve a mobile app. Django REST Framework adds serializers for validation, permission
classes and throttling. drf-spectacular generates Swagger documentation from the code.

**Why MySQL?** The data is relational and needs integrity: predictions belong to users and model
versions, events link rules, activities and alerts. MySQL gives foreign keys, transactions (used
for alert workflow row locks and model activation) and indexes for the time-window queries the
DLP engine runs constantly. It is mature, free and widely taught.

**Why JWT?** The API is stateless, so any server instance can verify a signed token without a
session store. The design deliberately mitigates JWT's weaknesses:
- The access token is short-lived (15 min) and kept in memory, not in `localStorage`, so it can't
  be read from storage by injected scripts.
- The refresh token sits in an HttpOnly, SameSite=Strict cookie scoped to `/api/auth/`.
- Refresh tokens rotate on every use and are blacklisted. Replaying an old one signs out every
  session of that user.

**Why K-Means?** Persona segmentation is unsupervised: the dataset has no "persona" column to learn
from. K-Means groups customers by similarity. It is fast, simple to explain, and its centroids are
directly interpretable ("the typical high spender is 37, earns 75k…"). New customers are assigned to
the nearest centroid.

**Why StandardScaler?** K-Means uses Euclidean distance. Without scaling, income (tens of thousands)
would swamp age (tens) and spending score (1–100). StandardScaler gives every feature mean 0 and
standard deviation 1, so each contributes fairly. The scaler is fitted on the training data and
saved, so new inputs are scaled identically.

**Why machine learning?** Hand-written rules ("spend > X means high spender") would use arbitrary
cut-offs chosen by us. K-Means discovers the groups actually present in 2,023 real customers,
including a split by age that we wouldn't have guessed.

**Why activity monitoring?** You can't detect or investigate what you don't record. The append-only
audit trail answers "who did what, when, from where". It is the raw material every detection rule
counts, and it gives accountability: even admin actions are logged and can't be edited.

**How does data leakage prevention work?** In layers:
1. **Prevent.** The access policy by sensitivity (others' confidential files aren't even listed),
   upload validation, and a check that stops a confidential file being re-uploaded as public.
2. **Detect.** Ten rules count recent activity in time windows (failed sign-ins, downloads, exports,
   denied access, token reuse, abnormal volume) against admin-set thresholds.
3. **Respond.** Automatic actions: block, lock the account, revoke sessions, quarantine a tampered
   file. Then alerts for human review.

**How are alerts generated?** An action is logged, then the engine loads the rule and counts
matching actions in its window. If the threshold is reached it creates a SecurityEvent, raises the
triggering log entry's severity, takes the rule's action and creates an Alert. Repeats inside the
cooldown only increase the event's hit count, so one attacker produces one alert. Admins
acknowledge alerts, then resolve them with a mandatory note, which closes the linked event.

**How is authorization implemented?** On the server, never trusting the client:
- DRF permission classes (`IsAdmin`) protect admin routes.
- `OwnedQuerysetMixin` filters every list and detail to the user's own rows, so others' objects
  return 404.
- The file policy module decides view, download, edit and delete by sensitivity and ownership.
- The role is read from the database user. A test sends a fake `role=ADMIN` and `X-Role` header and
  still gets 403.
- The React route guards only hide UI.

**How are files protected?**
1. Validation checks the magic bytes, not just the extension: an `.exe` renamed `.pdf` is caught,
   and so are Office files with macros.
2. Files are stored outside the web root under random names, so they can't be fetched by URL or
   guessed.
3. Every download is authorised by the policy, logged and passed to the DLP rules.
4. A SHA-256 integrity check runs on every download; a file modified on disk is quarantined.
5. Delete is soft, so evidence is kept.

## Harder follow-ups

**Your silhouette score is only 0.33. Isn't the model bad?** Real customer segments overlap. On the
usual interpretation, 0.26–0.50 means weak but real structure, which is typical for behavioural
data. We report it honestly rather than choosing k to inflate it. The clusters are also perfectly
stable: the adjusted Rand index is 1.0 across random seeds.

**Why k = 5 when silhouette is highest at k = 2?** At k = 2 the model just splits customers into
two halves along one axis. Income, spending and purchases are strongly correlated (r = 0.75–0.89),
so that split is only "low vs high spenders". The elbow is at k = 5, which gives interpretable
personas including a genuine moderate group. k = 3 doesn't produce a moderate group on this data.
Both metrics are reported, and changing k is one command.

**Why no accuracy?** Accuracy needs correct labels to compare against, and clustering has none.
We use the internal measures (silhouette, Davies–Bouldin, inertia) plus stability.

**What is "assignment certainty"?** It is 1 − d₁/d₂, comparing the distance to the nearest centroid
with the distance to the second nearest. 1 means the customer is right on the persona's centre; near
0 means they sit on the boundary between two personas. It is geometric, not a probability.

**Why is gender collected but not used?** The dataset has no gender column, so the model can't
learn from it. A 0/1 feature would also distort Euclidean distances. It is stored with each
prediction for reporting.

**Why names from the spending band instead of rank?** At k = 3 the rank-based name for a group with
spending score 69 would be "Moderate Spender", which is false. Naming from the actual centroid value
keeps labels honest. Admins can still rename them.

**Can your system stop all data leaks?** No, and we say so. It detects and blocks defined policy
violations inside the application. It can't stop someone photographing a screen, or misuse of data
after an authorised download.

**Why not store the JWT in localStorage?** Any script injected into the page (XSS) can read
`localStorage`. An HttpOnly cookie can't be read by JavaScript at all, and the access token only
lives in memory for 15 minutes.

**What if the detection engine crashes?** Detection fails open: the error is logged and the user's
request completes. Blocking fails closed: the file policy blocks access *before* the engine runs, so
an engine error can never let a blocked download through.

**How do you prevent N+1 queries?** Lists use `select_related`. Dashboards use single aggregate
queries with conditional `Count`. A test asserts the recent-activity endpoint runs a constant number
of queries for 20 rows.

**Future work:**
- antivirus scanning of uploads (ClamAV),
- anomaly detection with Isolation Forest alongside the z-score,
- email or SMS alert notifications,
- two-factor authentication for admins,
- retraining on a local (PKR) dataset.

## Version 2 features

Questions on encryption at rest, attribute-based access, email verification and alerts, 2FA,
Google/Facebook sign-in, the risk score, the supervised comparison and the chatbot are answered in
[`FEATURES_V2.md` §12](FEATURES_V2.md#12-expected-viva-questions). The one-line summaries:

- **Encryption**: AES-256-GCM, per-file keys wrapped by a master key (envelope encryption), chunked
  and authenticated; tampering → quarantine.
- **ABAC**: role + department + clearance, decided by one pure, unit-tested function that also
  explains denials.
- **Supervised check**: Logistic Regression reproduces the K-Means personas with 99.0% test accuracy,
  Random Forest 95.1%, against a 27.2% baseline. The personas are learnable, not random.

## Version 3 features

Multi-company isolation, file sharing, the protected persona view, the recommendations file and the
Linear vs Logistic Regression result are answered in
[`FEATURES_V3.md` §9](FEATURES_V3.md#9-expected-viva-questions). One-liners:

- **Isolation**: every company-owned row has `organization_id`; one helper (`tenant_filter`) scopes
  every query; other companies' records answer 404.
- **Sharing**: clearance + department + highly-confidential rules for every recipient,
  all-or-nothing, re-checked at download, with expiry, limits, revocation and audit.
- **Linear Regression 41% vs Logistic Regression 99%**: cluster IDs are categories, and K-Means
  boundaries are linear in the scaled space.
- **Deployment**: one Docker image; on Render's free tier with Aiven MySQL and Brevo email, on a
  custom domain with automatic HTTPS.
