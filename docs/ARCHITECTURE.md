# Secure Persona Prediction and Data Leakage Prevention System
## Phase 1 — Requirements Analysis & System Architecture

Version 1.0 · Status: Approved design baseline for Phases 2–18

---

## 0. Requirements analysis and design decisions

The brief is large, and several requirements overlap or pull against each other. The decisions below resolve them up front so the implementation stays consistent and defendable in the viva.

| # | Issue in the brief | Decision | Why (viva answer) |
|---|---|---|---|
| D1 | "Persona model" and "Prediction model" store almost the same fields | `Prediction` stores every prediction (full history). `PersonaProfile` is a one-to-one pointer from a user to their *latest* prediction. No duplicated feature columns. | Normalisation (3NF): each fact is stored once. |
| D2 | Persona names must not be hardcoded | Clusters are integers. A `PersonaLabel` table maps `(model_version, cluster_id) → label`. Admin can rename labels. | Retraining can change the number/order of clusters; a mapping table absorbs that. |
| D3 | K-Means has no probability output, but UI asks for "confidence" | We report an **assignment certainty** = `1 − d₁/d₂` (d₁ = distance to nearest centroid, d₂ = second nearest). Range 0–1. Documented as a heuristic, **not** a probability or accuracy. | Honest: clustering is unsupervised, so there is no "accuracy". |
| D4 | Gender is an input, but K-Means uses Euclidean distance | Gender is stored and shown in cluster analysis, but **excluded from clustering features by default** (configurable). | A 0/1 column dominates or distorts distances between scaled continuous features. |
| D5 | Thresholds must be configurable | `DetectionRule` table (threshold, window, severity, cooldown, enabled) editable by admin, seeded from defaults in settings. | Changes take effect without redeploying code. |
| D6 | Alerts could flood (e.g., one alert per failed login) | Every rule has a **cooldown**: the same rule + same user/IP produces at most one alert per cooldown window; further hits are attached to the existing event's metadata. | Alert fatigue is a real SOC problem. |
| D7 | Background jobs normally need Celery + Redis | **No Celery.** Rules run synchronously inside the request (cheap indexed COUNT queries). Behaviour baselines run via a management command (`run_behavior_analysis`) scheduled with cron / Windows Task Scheduler. | Fewer moving parts to install and defend. |
| D8 | Where to keep JWTs in the browser | Access token **in memory** (short-lived, 15 min). Refresh token in an **HttpOnly, SameSite=Strict cookie** (7 days, rotated, blacklisted on logout). | JavaScript (and therefore XSS) cannot read the refresh token. |
| D9 | "Total Users" on the *user* dashboard would leak system data to normal users | Dashboard APIs are **role-scoped**: admins see system-wide figures, users see their own. | Least privilege. |
| D10 | Activity page asks for a severity filter, but activities have no severity | `ActivityLog.severity` (INFO/LOW/MEDIUM/HIGH/CRITICAL), default INFO, raised when the DLP engine flags the action. | Keeps one timeline for normal and suspicious actions. |
| D11 | "Recommendations" app is listed but not specified | Persona-based recommendations stored in a `Recommendation` table keyed by a stable `persona_key` (e.g., `high_spender`). Admin-managed. | Minimal, real, and survives model retraining. |
| D12 | Roles | Two roles: `ADMIN`, `USER`. Stored as a field, checked **only on the backend** via DRF permission classes. The frontend role is used for display only. | Never trust client-side role values. |
| D13 | We cannot claim to stop all leaks | The system **detects, blocks defined policy violations, and alerts**. Out of scope: screenshots, copying data after an authorised download, network-level exfiltration, insider collusion. Stated in docs. | Honest limitation section for the report. |

---

## 1. Final system architecture

```mermaid
flowchart TB
    subgraph Client["Client tier (Browser)"]
        UI["React 18 + TypeScript SPA<br/>Vite · Tailwind · Recharts · Lucide"]
        AX["Axios API layer<br/>JWT interceptor · refresh-on-401"]
        UI --> AX
    end

    subgraph Web["Web tier"]
        NG["Nginx (production)<br/>serves SPA · proxies /api · TLS"]
    end

    subgraph App["Application tier — Django 5 + DRF (Gunicorn)"]
        MW["Middleware<br/>Request context · Activity logging · Security headers"]
        AUTH["Auth & RBAC<br/>SimpleJWT · permission classes · throttling"]
        API["REST API views / viewsets<br/>unified response envelope"]
        SVC["Service layer"]
        DLP["DLP / Risk engine<br/>rule evaluation · event · alert"]
        BEH["Behaviour analysis service<br/>indicators · baselines · z-scores"]
        ML["ML inference service<br/>cached scaler + K-Means"]
        FS["File security service<br/>validation · hashing · authorised streaming"]
        MW --> AUTH --> API --> SVC
        SVC --> DLP
        SVC --> BEH
        SVC --> ML
        SVC --> FS
        BEH --> DLP
    end

    subgraph Data["Data tier"]
        DB[("MySQL 8<br/>InnoDB · utf8mb4")]
        STORE[["Private file storage<br/>outside web root"]]
        MODELS[["saved_models/&lt;version&gt;/<br/>persona_model.joblib · scaler.joblib · metadata.json"]]
    end

    AX -- HTTPS JSON --> NG --> MW
    SVC --> DB
    DLP --> DB
    FS --> STORE
    ML --> MODELS
    TRAIN["Offline training pipeline<br/>manage.py train_persona_model"] --> MODELS
    TRAIN --> DB
```

**Layering rule:** views never contain business logic. Views validate input (serializers), call a service, and return a response. Services own logic, database writes, and calls to the DLP engine. This keeps each piece testable and easy to explain.

---

## 2. Frontend architecture

### 2.1 Stack and justification
React 18 + TypeScript (type-safe API contracts), Vite (fast dev server and build), Tailwind CSS (consistent design tokens without a heavy UI kit), React Router 6 (nested and protected routes), Axios (interceptors for JWT), Recharts (declarative charts), Lucide React (icons). Vitest + React Testing Library for tests.

**State management:** React Context + `useReducer` for authentication only; page data via small custom hooks (`useApi`, `usePaginatedList`). Redux/Zustand/React Query are not added, because the app has one piece of global state (the session) and everything else is page-local. This satisfies "no unnecessary dependencies".

### 2.2 Folder structure

```text
frontend/
├── index.html
├── package.json · tsconfig.json · vite.config.ts · tailwind.config.js · postcss.config.js
├── .env.example                  # VITE_API_BASE_URL=
└── src/
    ├── main.tsx · App.tsx
    ├── api/
    │   ├── client.ts             # axios instance, interceptors, refresh queue
    │   ├── authApi.ts  userApi.ts  dashboardApi.ts  personaApi.ts
    │   ├── predictionApi.ts  activityApi.ts  alertApi.ts  securityApi.ts
    │   ├── fileApi.ts  recommendationApi.ts
    ├── types/                    # TS interfaces mirroring API contracts
    ├── context/AuthContext.tsx   # session, user, login/logout, bootstrap via /auth/me
    ├── hooks/                    # useApi, usePaginatedList, useDebounce, useToast
    ├── routes/
    │   ├── AppRoutes.tsx
    │   ├── ProtectedRoute.tsx    # requires session
    │   └── AdminRoute.tsx        # requires role=ADMIN (UX only; backend enforces)
    ├── layouts/                  # AuthLayout, DashboardLayout (sidebar + topbar)
    ├── components/
    │   ├── ui/                   # Button, Card, Badge, Modal, Input, Select, Spinner,
    │   │                         # Table, Pagination, EmptyState, Toast, ConfirmDialog
    │   ├── charts/               # PieCard, LineCard, BarCard (Recharts wrappers)
    │   └── domain/               # SeverityBadge, SensitivityBadge, StatCard, FileDropzone
    ├── pages/
    │   ├── auth/                 # LoginPage, RegisterPage
    │   ├── DashboardPage.tsx
    │   ├── predictions/          # PredictPage, PredictionHistoryPage
    │   ├── ActivityPage.tsx  AlertsPage.tsx  FilesPage.tsx  SettingsPage.tsx
    │   ├── admin/                # AdminDashboard, UsersPage, SecurityEventsPage,
    │   │                         # DetectionRulesPage, ModelsPage
    │   └── NotFoundPage.tsx · ForbiddenPage.tsx
    ├── utils/                    # formatters, validators (password strength), constants
    └── __tests__/
```

### 2.3 Routes

| Path | Page | Access |
|---|---|---|
| `/login`, `/register` | Auth pages | Public (redirect if logged in) |
| `/dashboard` | Dashboard (role-scoped data) | Authenticated |
| `/predict`, `/predictions` | Prediction form, history | Authenticated |
| `/activity` | Activity monitoring (own; admin: all) | Authenticated |
| `/alerts` | Alerts (own; admin: all + actions) | Authenticated |
| `/files` | Protected files | Authenticated |
| `/settings` | Profile + security | Authenticated |
| `/admin`, `/admin/users`, `/admin/security-events`, `/admin/rules`, `/admin/models` | Admin panel | ADMIN |

### 2.4 Token flow in the client
On load, `AuthContext` calls `POST /api/auth/token/refresh/` (cookie sent automatically). If it succeeds, the new access token is held in memory and `/api/auth/me/` loads the user. The Axios response interceptor catches a 401, performs **one** refresh (concurrent requests wait in a queue), and retries; if refresh fails, the session is cleared and the user goes to `/login`.

---

## 3. Backend architecture

### 3.1 Django apps

```text
backend/
├── manage.py · requirements.txt · .env.example · pytest.ini
├── config/            settings/{base,dev,prod,test}.py · urls.py · wsgi.py · asgi.py
├── common/            response envelope renderer, exception handler, pagination,
│                      base models (TimeStamped), permissions, throttles, utils (client IP)
├── accounts/          custom User, register/login/logout/me/profile/password, user admin API
├── personas/          ModelVersion, PersonaLabel, PersonaProfile, label admin API
├── ml_models/         preprocess.py, train_persona_model.py, predict_persona.py,
│                      saved_models/, management command train_persona_model
├── predictions/       Prediction model, predict/history/stats/export APIs
├── activity/          ActivityLog model, logging middleware, activity service, APIs
├── data_protection/   DetectionRule, SecurityEvent, DLP engine, behaviour analysis,
│                      management command run_behavior_analysis
├── alerts/            Alert model, alert service, acknowledge/resolve APIs
├── files/             ProtectedFile model, validators, storage, upload/download APIs
├── dashboard/         aggregation services (no models)
└── recommendations/   Recommendation model + API
```

The DLP engine lives in `data_protection`; `security` in the URL space (`/api/security/`) maps to it.

### 3.2 Request lifecycle

```mermaid
sequenceDiagram
    participant C as React client
    participant M as Middleware
    participant P as Auth + Permissions + Throttle
    participant V as View / Serializer
    participant S as Service
    participant E as DLP engine
    participant D as MySQL
    C->>M: HTTPS request + Bearer token
    M->>M: attach request_id, client IP, user agent
    M->>P: forward
    alt invalid token / no permission / throttled
        P-->>M: 401 / 403 / 429
        M->>D: ActivityLog(UNAUTHORIZED_REQUEST)
        M->>E: evaluate UNAUTHORIZED_BURST rule
        M-->>C: error envelope
    else allowed
        P->>V: validated request
        V->>S: call service with clean data
        S->>D: read / write
        S->>E: evaluate relevant rules
        E->>D: SecurityEvent / Alert (if triggered)
        S-->>V: result
        V-->>C: success envelope
    end
```

**Two kinds of logging, no double counting:** services write *semantic* activities (LOGIN, FILE_DOWNLOAD, PREDICTION…) with meaningful descriptions. The middleware only writes entries for rejected requests (401/403/429) and 5xx errors, which never reach a service.

### 3.3 Cross-cutting components

| Component | Implementation |
|---|---|
| Response envelope | Custom `JSONRenderer` wraps successful data in `{success, message, data}`; custom `EXCEPTION_HANDLER` produces `{success:false, message, error_code, errors}` |
| Pagination | `PageNumberPagination` → `data: {results, count, page, page_size, total_pages}`; `page_size` max 100 |
| Filtering/search/ordering | `django-filter` FilterSets + DRF `SearchFilter`, `OrderingFilter` with explicit allow-lists |
| Throttling | `AnonRateThrottle` 60/min, `UserRateThrottle` 600/min, `ScopedRateThrottle`: `login` 10/min, `register` 5/min, `upload` 30/hour, `predict` 60/min |
| API docs | `drf-spectacular`: `/api/schema/`, `/api/docs/` (Swagger UI), `/api/redoc/` |
| Config | `django-environ` reads `.env`; missing `SECRET_KEY` in prod raises at startup |
| Client IP | `REMOTE_ADDR` by default; `X-Forwarded-For` only if `TRUSTED_PROXY_COUNT > 0` (prevents IP spoofing in logs) |

### 3.4 Backend dependencies (planned `requirements.txt`)
Django 5.x, djangorestframework, djangorestframework-simplejwt (with token_blacklist), drf-spectacular, django-filter, django-cors-headers, django-environ, mysqlclient, numpy, pandas, scikit-learn, joblib, filetype (pure-Python magic-byte detection, works on Windows), gunicorn; dev: pytest, pytest-django, factory-boy, coverage.

---

## 4. Database design (MySQL 8, InnoDB, utf8mb4)

### 4.1 ER diagram

```mermaid
erDiagram
    USER ||--o| PERSONA_PROFILE : has
    USER ||--o{ PREDICTION : makes
    USER ||--o{ ACTIVITY_LOG : performs
    USER ||--o{ SECURITY_EVENT : "subject of"
    USER ||--o{ ALERT : "concerns"
    USER ||--o{ PROTECTED_FILE : owns
    MODEL_VERSION ||--o{ PERSONA_LABEL : defines
    MODEL_VERSION ||--o{ PREDICTION : "produced by"
    PERSONA_LABEL ||--o{ PREDICTION : "assigned in"
    PREDICTION ||--o| PERSONA_PROFILE : "latest for"
    ACTIVITY_LOG ||--o{ SECURITY_EVENT : triggers
    SECURITY_EVENT ||--o{ ALERT : raises
    ACTIVITY_LOG ||--o{ ALERT : "related to"
    DETECTION_RULE ||--o{ SECURITY_EVENT : "fired by"

    USER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password "PBKDF2 hash"
        varchar first_name
        varchar last_name
        varchar phone
        smallint age
        varchar gender
        varchar role "ADMIN|USER"
        bool is_active
        datetime locked_until
        datetime last_login
        datetime created_at
        datetime updated_at
    }
    MODEL_VERSION {
        bigint id PK
        varchar version UK
        varchar algorithm
        smallint n_clusters
        json feature_names
        float silhouette_score
        float inertia
        int trained_rows
        float davies_bouldin
        varchar artifact_dir "relative, never exposed"
        json metadata
        bool is_active
        datetime created_at
    }
    PERSONA_LABEL {
        bigint id PK
        bigint model_version_id FK
        smallint cluster_id
        varchar key "stable slug"
        varchar label
        text description
        varchar color
    }
    PREDICTION {
        bigint id PK
        bigint user_id FK
        bigint model_version_id FK
        bigint persona_label_id FK
        smallint age
        varchar gender
        decimal income
        decimal spending_score
        decimal activity_frequency
        json extra_features
        smallint cluster_id
        float confidence
        float distance_to_centroid
        datetime created_at
    }
    PERSONA_PROFILE {
        bigint user_id PK,FK
        bigint current_prediction_id FK
        datetime updated_at
    }
    ACTIVITY_LOG {
        bigint id PK
        bigint user_id FK "nullable"
        varchar action
        varchar description
        varchar severity
        varchar ip_address
        varchar user_agent
        varchar endpoint
        varchar http_method
        smallint status_code
        json metadata "redacted"
        datetime timestamp
    }
    DETECTION_RULE {
        bigint id PK
        varchar code UK
        varchar name
        int threshold
        int window_minutes
        int cooldown_minutes
        varchar severity
        bool is_enabled
        json parameters "rule-specific extras"
        datetime updated_at
    }
    SECURITY_EVENT {
        bigint id PK
        bigint user_id FK "nullable"
        bigint activity_id FK "nullable"
        bigint rule_id FK "nullable"
        varchar event_type
        varchar resource
        varchar severity
        text description
        varchar source_ip
        varchar user_agent
        varchar status
        varchar action_taken
        json metadata
        int hit_count "repeats inside cooldown"
        datetime timestamp
        datetime last_seen_at
    }
    ALERT {
        bigint id PK
        bigint user_id FK "nullable"
        bigint security_event_id FK
        bigint related_activity_id FK "nullable"
        varchar alert_type
        varchar title
        text message
        varchar severity
        varchar status
        bigint acknowledged_by_id FK
        datetime acknowledged_at
        bigint resolved_by_id FK
        datetime resolved_at
        text resolution_note
        datetime created_at
    }
    PROTECTED_FILE {
        bigint id PK
        bigint owner_id FK
        varchar original_filename
        varchar secure_filename UK "uuid4 + ext"
        varchar mime_type
        varchar extension
        bigint size_bytes
        char sha256
        varchar sensitivity
        varchar security_status
        varchar storage_path "relative, never exposed"
        varchar description
        bool is_deleted "soft delete"
        datetime deleted_at
        datetime uploaded_at
    }
    RECOMMENDATION {
        bigint id PK
        varchar persona_key
        varchar title
        text body
        smallint priority
        bool is_active
    }
```

### 4.2 Enumerations
- **role:** ADMIN, USER · **gender:** MALE, FEMALE, OTHER, PREFER_NOT_TO_SAY
- **activity.action:** REGISTER, LOGIN, LOGOUT, LOGIN_FAILED, TOKEN_REFRESH, PROFILE_UPDATE, PASSWORD_CHANGE, PREDICTION, FILE_UPLOAD, FILE_ACCESS, FILE_DOWNLOAD, FILE_DELETE, DATA_EXPORT, UNAUTHORIZED_REQUEST, SECURITY_EVENT
- **severity (events/alerts):** LOW, MEDIUM, HIGH, CRITICAL (activity adds INFO)
- **security_event.event_type:** UNAUTHORIZED_ACCESS, SUSPICIOUS_DOWNLOAD, SUSPICIOUS_UPLOAD, MULTIPLE_FAILED_ATTEMPTS, SENSITIVE_FILE_ACCESS, ABNORMAL_ACTIVITY, DATA_EXPORT, TOKEN_ABUSE
- **security_event.status:** OPEN, INVESTIGATING, CLOSED · **action_taken:** LOGGED, ALERTED, BLOCKED, ACCOUNT_LOCKED
- **alert.status:** NEW, ACKNOWLEDGED, RESOLVED
- **file.sensitivity:** PUBLIC, INTERNAL, CONFIDENTIAL, HIGHLY_CONFIDENTIAL · **security_status:** CLEAN, FLAGGED, QUARANTINED

### 4.3 Indexes (chosen from the actual query patterns)

| Table | Index | Serves |
|---|---|---|
| activity_log | (user_id, timestamp), (action, timestamp), (ip_address, action, timestamp), (severity, timestamp), (timestamp) | Per-user timelines; DLP window counts ("downloads by user in last 5 min"); failed logins by IP; dashboard trends |
| security_event | (user_id, event_type, timestamp), (source_ip, event_type, timestamp), (rule_id, last_seen_at), (severity, timestamp), (status) | Rule cooldown checks per user or IP; dashboards |
| alert | (status, severity), (user_id, created_at), (created_at) | Alert queue; recent alerts |
| prediction | (user_id, created_at), (persona_label_id), (created_at) | History; persona distribution |
| protected_file | (owner_id, uploaded_at), (sensitivity), (sha256), (is_deleted, uploaded_at) | File list; policy checks; duplicate detection; hiding soft-deleted files |
| persona_label | UNIQUE (model_version_id, cluster_id) | Label lookup at prediction time |

Query rules: list endpoints use `select_related` for FK columns shown in tables (user, persona_label, model_version, owner), counts use `aggregate`/`annotate` with `TruncDate`, and every list is paginated.

---

## 5. API specification

All endpoints are prefixed with `/api/`. "Own" means a USER sees only their own records; ADMIN sees all. Object-level checks are enforced in `get_queryset()` so a USER requesting another user's object gets **404** (does not reveal existence).

### 5.1 Auth — `/api/auth/`
| Method | Path | Access | Notes |
|---|---|---|---|
| POST | `register/` | Public, throttled | Validates uniqueness, Django password validators; returns user (no tokens) |
| POST | `login/` | Public, throttled | username **or** email + password → access token in body, refresh in HttpOnly cookie; lock check |
| POST | `logout/` | Auth | Blacklists refresh token, clears cookie |
| POST | `token/refresh/` | Cookie | Rotates refresh; reuse of blacklisted token → TOKEN_ABUSE event |
| GET | `me/` | Auth | Current user profile |
| PUT/PATCH | `profile/` | Auth | Name, email, phone, age, gender |
| PUT | `change-password/` | Auth | Old + new password; blacklists existing refresh tokens |

### 5.2 Domain APIs
| Method | Path | Access |
|---|---|---|
| GET | `users/` · `users/{id}/` | Admin |
| PATCH / DELETE | `users/{id}/` (role, is_active) — admin cannot demote/deactivate self | Admin |
| POST | `users/{id}/unlock/` | Admin |
| GET | `dashboard/summary/` · `dashboard/charts/?days=30` · `dashboard/recent-activity/` · `dashboard/recent-alerts/` | Auth (role-scoped) |
| GET | `personas/labels/` (active model) · `personas/me/` | Auth |
| GET | `personas/models/` · POST `personas/models/{id}/activate/` · PATCH `personas/labels/{id}/` | Admin |
| POST | `predictions/` | Auth, throttled |
| GET | `predictions/` (search, persona, user, date_from, date_to, ordering) · `predictions/{id}/` · `predictions/stats/` | Own / Admin |
| GET | `predictions/export/` (CSV) | Own / Admin — monitored as DATA_EXPORT |
| GET | `activities/` (search, action, severity, user, date range) · `activities/{id}/` · `activities/stats/` | Own / Admin |
| GET | `alerts/` · `alerts/{id}/` · `alerts/stats/` | Own / Admin |
| POST | `alerts/{id}/acknowledge/` · `alerts/{id}/resolve/` | Admin |
| GET | `security/events/` · `security/events/{id}/` · PATCH status | Admin |
| GET / PATCH | `security/rules/` · `security/rules/{id}/` | Admin |
| GET | `security/behavior/me/` · `security/behavior/{user_id}/` | Auth / Admin |
| GET / POST | `files/` (multipart upload) | Auth (list filtered by access policy) |
| GET / PATCH / DELETE | `files/{id}/` | Per policy (below) |
| GET | `files/{id}/download/` | Per policy; streamed |
| GET | `recommendations/` (for current persona) · admin CRUD | Auth / Admin |
| GET | `schema/` · `docs/` · `redoc/` | Public in dev, Admin in prod |

### 5.3 Response format
```json
{ "success": true,  "message": "Prediction created", "data": { } }
{ "success": false, "message": "Validation failed", "error_code": "VALIDATION_ERROR", "errors": { "age": ["Must be between 18 and 100."] } }
```
Error codes: VALIDATION_ERROR (400), AUTHENTICATION_FAILED / TOKEN_INVALID (401), PERMISSION_DENIED / POLICY_BLOCKED / ACCOUNT_LOCKED (403), NOT_FOUND (404), FILE_TOO_LARGE (413), UNSUPPORTED_FILE_TYPE (415), THROTTLED (429), MODEL_UNAVAILABLE (503), SERVER_ERROR (500 — generic message, details only in server logs).

### 5.4 Prediction request/response
```json
POST /api/predictions/
{ "age": 32, "gender": "FEMALE", "income": 65000, "spending_score": 72, "activity_frequency": 14 }

201 → data: {
  "id": 118, "persona": { "key": "high_spender", "label": "High Spender", "color": "#10b981" },
  "cluster_id": 2, "confidence": 0.61,
  "input": { "age": 32, "gender": "FEMALE", "income": 65000, "spending_score": 72, "activity_frequency": 14 },
  "model_version": "v1-2026-09-25", "created_at": "2026-09-25T10:14:03Z",
  "recommendations": [ … ]
}
```

---

## 6. Machine learning architecture

```mermaid
flowchart LR
    A[Raw dataset CSV] --> B[Cleaning<br/>types · missing values · duplicates · range checks]
    B --> C[Feature selection<br/>age · income · spending_score · activity_frequency]
    C --> D[StandardScaler<br/>fit on training data]
    D --> E[Choose k<br/>Elbow inertia k=2..10<br/>+ Silhouette score]
    E --> F[KMeans k*, n_init=10, random_state=42]
    F --> G[Cluster analysis<br/>centroids in original units · sizes]
    G --> H[Persona assignment<br/>rank centroids → default labels<br/>admin can rename]
    H --> I[Save artifacts<br/>persona_model.joblib · scaler.joblib · metadata.json]
    I --> J[Register ModelVersion + PersonaLabels in MySQL]
    J --> K[Prediction API<br/>load once, cache in memory]
```

**Files**
```text
ml_models/
├── preprocess.py            # load_csv, clean, select_features, validate ranges
├── train_persona_model.py   # elbow + silhouette sweep, fit, analyse, save, plots
├── predict_persona.py       # PersonaPredictor: loads artifacts once, predict(features)
├── management/commands/train_persona_model.py
├── data/                    # training CSV (not personal data of real users)
└── saved_models/<version>/  persona_model.joblib · scaler.joblib · metadata.json
                             elbow.png · silhouette.png · cluster_profile.csv
```

**Evaluation (reported honestly).** Clustering has no ground-truth labels, so there is **no accuracy**. We report inertia per k (elbow curve), silhouette score per k (−1 to 1; higher = better separated), cluster sizes, and centroid profiles. Optionally the Davies–Bouldin index. The chosen k and the exact scores are whatever the real data produces; they are written into `metadata.json` and the `ModelVersion` row, and displayed in the admin Models page.

**Persona naming.** After training, clusters are ranked by their centroid spending score. For k = 3 the default labels are Low / Moderate / High Spender; for other k they become descriptive defaults ("Segment 4 — high income, low spending"). Labels are rows in `PersonaLabel`, so nothing in the code depends on the names.

**Inference.** `PersonaPredictor` loads the active version once per process (cached; invalidated when the admin activates another version). Input is validated by the serializer, ordered by `metadata.feature_names`, scaled with the saved scaler, then `kmeans.predict` + `transform` (distances) give the cluster and the certainty from D3.

---

## 7. Security architecture

| Layer | Control |
|---|---|
| Transport | HTTPS in production (Nginx), HSTS, `SECURE_*` settings, secure cookies |
| Authentication | SimpleJWT: access 15 min (memory), refresh 7 days (HttpOnly, SameSite=Strict, rotated, blacklist on rotation/logout/password change) |
| Passwords | Django PBKDF2-SHA256 hashing; validators: min length 8, not common, not numeric, not similar to user attributes; frontend strength meter mirrors these |
| Brute force | Scoped throttle on login + DLP rule `FAILED_LOGIN_BURST` → temporary `locked_until` |
| Authorization | DRF permission classes `IsAdmin`, `IsOwnerOrAdmin`, `FileAccessPolicy`; querysets filtered by user; role read from DB, never from request body |
| Input | Serializers with explicit fields (no `__all__`), range validators, ORM only (parameterised SQL → no SQL injection) |
| Files | Allow-listed extensions + magic-byte check, size limit, uuid4 storage names, storage outside web root, path resolved and verified under storage root, SHA-256, streamed via `FileResponse` with `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` |
| CORS / CSRF | `django-cors-headers` allowing only `FRONTEND_URL` with credentials; API uses Bearer tokens (not CSRF-prone); the refresh cookie is SameSite=Strict and the refresh view checks `Origin` |
| Headers | `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, CSP on Nginx |
| Errors | Generic 500 messages; stack traces only in server logs; `DEBUG=False` in prod |
| Logging hygiene | Redaction filter removes `password`, `token`, `refresh`, `access`, `authorization`, `secret` keys from any logged metadata |
| Secrets | `.env` only, `.env.example` committed with blanks, `.gitignore` covers `.env`, media, saved_models data |
| Audit | Every security-relevant action writes an immutable ActivityLog row (no update/delete API) |

**File access policy**

| Sensitivity | View / download | Delete / change sensitivity | Extra |
|---|---|---|---|
| PUBLIC | Any authenticated user | Owner, Admin | — |
| INTERNAL | Any authenticated user | Owner, Admin | — |
| CONFIDENTIAL | Owner, Admin | Owner, Admin | Denied attempt → HIGH event + alert |
| HIGHLY_CONFIDENTIAL | Owner, Admin | Admin only | Every authorised access → audit event; denied attempt → **CRITICAL** event + alert |

---

## 8. Data leakage prevention workflow

### 8.1 Engine flow

```mermaid
flowchart TD
    A[Action happens<br/>login · download · upload · export · 403 · refresh] --> B[Service writes ActivityLog]
    B --> C[DLP engine: evaluate rules for this action]
    C --> D{Rule enabled?}
    D -- no --> Z[Done]
    D -- yes --> E[Count matching activities<br/>in rule window · indexed query]
    E --> F{Count ≥ threshold<br/>or policy violated?}
    F -- no --> Z
    F -- yes --> G{Same rule + subject<br/>inside cooldown?}
    G -- yes --> H[Append hit to existing event metadata] --> Z
    G -- no --> I[Create SecurityEvent<br/>severity from rule]
    I --> J{Blocking rule?}
    J -- yes --> K[Deny request 403 POLICY_BLOCKED<br/>or lock account]
    J -- no --> L[Allow request]
    K --> M[Create Alert NEW]
    L --> N{Severity ≥ alert level?}
    N -- yes --> M
    N -- no --> Z
    M --> O[Visible on Alerts page + dashboard]
```

### 8.2 Default rules (all editable in `DetectionRule`)

| Code | Condition (default) | Event type | Severity | Action |
|---|---|---|---|---|
| FAILED_LOGIN_BURST | ≥ 5 failed logins for one account **or** one IP in 15 min | MULTIPLE_FAILED_ATTEMPTS | HIGH | Lock account 15 min, alert |
| UNAUTHORIZED_BURST | ≥ 5 responses 401/403 for one user/IP in 10 min | UNAUTHORIZED_ACCESS | MEDIUM | Alert |
| CONFIDENTIAL_DENIED | Unauthorised access to a CONFIDENTIAL file | UNAUTHORIZED_ACCESS | HIGH | Block, alert |
| HIGHLY_CONFIDENTIAL_DENIED | Unauthorised access to a HIGHLY_CONFIDENTIAL file | UNAUTHORIZED_ACCESS | CRITICAL | Block, alert |
| SENSITIVE_ACCESS_AUDIT | Authorised download of HIGHLY_CONFIDENTIAL file | SENSITIVE_FILE_ACCESS | LOW | Log only |
| EXCESSIVE_DOWNLOADS | ≥ 10 downloads by one user in 5 min | SUSPICIOUS_DOWNLOAD | HIGH | Alert (optionally block further downloads for window) |
| SUSPICIOUS_UPLOAD | Rejected file (disguised type / blocked extension) **or** ≥ 20 uploads in 10 min | SUSPICIOUS_UPLOAD | MEDIUM | Reject file, alert |
| BULK_EXPORT | ≥ 3 exports in 60 min or one export > 5 000 rows | DATA_EXPORT | MEDIUM | Alert |
| ABNORMAL_ACTIVITY | Hourly request count z-score > 3 vs the user's own 14-day baseline (needs ≥ 7 days of data) | ABNORMAL_ACTIVITY | MEDIUM | Alert |
| TOKEN_REUSE | A blacklisted/rotated refresh token is presented again | TOKEN_ABUSE | HIGH | Revoke all user refresh tokens, alert |

### 8.3 Behaviour analysis
For each user over a window (default 24 h and 7 d): logins, failed logins, downloads, uploads, file accesses, predictions, total requests, distinct IPs, share of sensitive-file accesses, and activity outside the user's usual hours. The baseline is the user's own mean and standard deviation over 14 days; a z-score tells how unusual today is **for that user**. This is statistical anomaly detection, explainable line by line. The service powers `security/behavior/…` endpoints and the ABNORMAL_ACTIVITY rule (run by `manage.py run_behavior_analysis`).

### 8.4 Stated limitations
The system detects and blocks **defined** policy violations inside this application. It cannot stop a legitimately authorised user from copying data they are allowed to see, screenshots, or exfiltration outside the application. Thresholds trade false positives against missed detections and must be tuned for a real deployment.

---

## 9. Implementation roadmap

Each phase ends with a verification gate. Nothing moves forward until the gate passes.

| Phase | Deliverable | Verification gate |
|---|---|---|
| 1 | This document | Reviewed and approved |
| 2 | Monorepo skeleton, configs, `.env.example`, `.gitignore`, settings split, all Django apps registered, Vite + Tailwind scaffold | `manage.py check` passes; `npm run build` passes |
| 3 | Frontend: design system components, layouts, routing, all pages wired to the typed API layer | Type-check + build pass |
| 4–5 | Backend models, migrations, admin registration, common layer (envelope, pagination, exception handler, permissions) | Migrations apply on MySQL and SQLite (tests) |
| 6 | Auth: register, login, refresh cookie, logout blacklist, me, profile, password; RBAC | Auth test suite green |
| 7–8 | ML pipeline trained on the chosen dataset; prediction service + API; persona labels | Elbow/silhouette artifacts produced; prediction tests green |
| 9 | Activity service + middleware + APIs | Activity tests green |
| 10 | DLP engine, rules, behaviour analysis, management command | Rule tests (each threshold, cooldown, blocking) green |
| 11 | Protected files: validation, storage, policy, download streaming | Path traversal, spoofed type, oversize, unauthorised download tests green |
| 12 | Alerts: generation, acknowledge/resolve workflow | Alert tests green |
| 13 | Dashboard aggregations (role-scoped) | Query-count tests (no N+1) |
| 14 | Full integration with the React app | Manual end-to-end walkthrough of every page |
| 15 | Backend pytest suite + Vitest component tests | All green, coverage report |
| 16 | Security audit checklist (Section 7) | Every item checked |
| 17 | README, API docs, 9 FYP diagrams, viva notes | — |
| 18 | Demo seed command (`manage.py seed_demo`), demo script, final ZIP | Clean install from ZIP succeeds |
