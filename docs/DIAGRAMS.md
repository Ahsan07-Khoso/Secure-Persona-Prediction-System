# FYP Diagrams

All nine diagrams are rendered to PNG in `docs/figures/` for the report. Their Mermaid source is in
`docs/diagrams/*.mmd`, so they can be edited and re-rendered:

```
npx -p @mermaid-js/mermaid-cli mmdc -i docs/diagrams/07-dlp-flow.mmd -o docs/figures/07-dlp-flow.png -w 1600 -b white
```

## 1. System Architecture

Four tiers. The browser talks only to Nginx, which serves the React build and proxies `/api` to Django. Inside Django, requests pass middleware, then authentication, role checks and throttling, then the endpoint. Endpoints call services, which use the DLP engine, the persona predictor and the file security module.

![1. System Architecture](figures/01-system-architecture.png)

<details><summary>Mermaid source</summary>

```mermaid
flowchart TB
    subgraph Client["Client tier"]
        UI["React + TypeScript SPA<br/>Vite, Tailwind, Recharts"]
        AX["Axios API layer<br/>JWT in memory, refresh on 401"]
        UI --> AX
    end
    subgraph Web["Web tier"]
        NG["Nginx<br/>TLS, CSP, serves SPA, proxies /api"]
    end
    subgraph App["Application tier: Django REST Framework"]
        MW["Middleware<br/>security headers, rejected-request monitor"]
        AUTH["Authentication and RBAC<br/>SimpleJWT, permission classes, throttling"]
        API["REST endpoints<br/>uniform JSON envelope, Swagger"]
        SVC["Service layer"]
        DLP["DLP engine<br/>10 configurable rules"]
        BEH["Behaviour analysis<br/>per-user z-score"]
        ML["Persona predictor<br/>cached scaler + K-Means"]
        FS["File security<br/>validation, policy, integrity"]
        MW --> AUTH --> API --> SVC
        SVC --> DLP
        SVC --> ML
        SVC --> FS
        BEH --> DLP
    end
    subgraph Data["Data tier"]
        DB[("MySQL 8")]
        ST[["Private file storage"]]
        MD[["Model artifacts<br/>joblib + metadata.json"]]
    end
    AX -- "HTTPS JSON" --> NG --> MW
    SVC --> DB
    DLP --> DB
    FS --> ST
    ML --> MD
    TR["Offline training<br/>manage.py train_persona_model"] --> MD
    TR --> DB
```

</details>

## 2. Use Case Diagram

Two human actors plus the scheduler. Administrators can do everything a user can, plus the management and investigation use cases. (Mermaid has no UML use-case notation, so actors and use cases are drawn as rounded nodes.)

![2. Use Case Diagram](figures/02-use-case.png)

<details><summary>Mermaid source</summary>

```mermaid
flowchart LR
    U(["User"])
    A(["Administrator"])
    T(["Scheduler"])
    subgraph S["Secure Persona Prediction and Data Leakage Prevention System"]
        UC1(["Register and sign in"])
        UC2(["Predict persona"])
        UC3(["View prediction history"])
        UC4(["Upload and download protected files"])
        UC5(["View own activity and alerts"])
        UC6(["Manage profile and password"])
        UC7(["Manage users, roles and locks"])
        UC8(["Review and resolve alerts"])
        UC9(["Investigate security events"])
        UC10(["Tune detection rules"])
        UC11(["Activate models and rename personas"])
        UC12(["View system dashboard"])
        UC13(["Run behaviour analysis"])
    end
    U --- UC1
    U --- UC2
    U --- UC3
    U --- UC4
    U --- UC5
    U --- UC6
    A --- UC1
    A --- UC7
    A --- UC8
    A --- UC9
    A --- UC10
    A --- UC11
    A --- UC12
    A --- UC2
    A --- UC4
    T --- UC13
```

</details>

## 3. Entity–Relationship Diagram

Eleven tables in third normal form. `PersonaProfile` points to a user's latest prediction instead of duplicating its columns. `PersonaLabel` separates human-readable names from cluster numbers. Security events link the activity that triggered them, the rule that fired and the alerts they raised.

![3. Entity–Relationship Diagram](figures/03-er-diagram.png)

<details><summary>Mermaid source</summary>

```mermaid
erDiagram
    USER ||--o| PERSONA_PROFILE : has
    USER ||--o{ PREDICTION : makes
    USER ||--o{ ACTIVITY_LOG : performs
    USER ||--o{ SECURITY_EVENT : "subject of"
    USER ||--o{ ALERT : concerns
    USER ||--o{ PROTECTED_FILE : owns
    MODEL_VERSION ||--o{ PERSONA_LABEL : defines
    MODEL_VERSION ||--o{ PREDICTION : "produced by"
    PERSONA_LABEL ||--o{ PREDICTION : "assigned in"
    PREDICTION ||--o| PERSONA_PROFILE : "latest for"
    ACTIVITY_LOG ||--o{ SECURITY_EVENT : triggers
    DETECTION_RULE ||--o{ SECURITY_EVENT : "fired by"
    SECURITY_EVENT ||--o{ ALERT : raises
    USER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password "PBKDF2 hash"
        varchar role "ADMIN or USER"
        smallint age
        varchar gender
        bool is_active
        datetime locked_until
        datetime last_login
    }
    MODEL_VERSION {
        bigint id PK
        varchar version UK
        smallint n_clusters
        json feature_names
        float silhouette_score
        float davies_bouldin
        varchar artifact_dir "internal"
        bool is_active
    }
    PERSONA_LABEL {
        bigint id PK
        bigint model_version_id FK
        smallint cluster_id
        varchar key
        varchar label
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
        int activity_frequency
        float confidence "assignment certainty"
        datetime created_at
    }
    PERSONA_PROFILE {
        bigint user_id PK
        bigint current_prediction_id FK
    }
    ACTIVITY_LOG {
        bigint id PK
        bigint user_id FK
        varchar action
        varchar severity
        varchar ip_address
        varchar endpoint
        smallint status_code
        json metadata "redacted"
        datetime timestamp
    }
    DETECTION_RULE {
        bigint id PK
        varchar code UK
        int threshold
        int window_minutes
        int cooldown_minutes
        varchar severity
        bool is_enabled
    }
    SECURITY_EVENT {
        bigint id PK
        bigint user_id FK
        bigint activity_id FK
        bigint rule_id FK
        varchar event_type
        varchar severity
        varchar status
        varchar action_taken
        int hit_count
        datetime timestamp
    }
    ALERT {
        bigint id PK
        bigint user_id FK
        bigint security_event_id FK
        varchar severity
        varchar status
        datetime resolved_at
        text resolution_note
    }
    PROTECTED_FILE {
        bigint id PK
        bigint owner_id FK
        varchar original_filename
        varchar secure_filename UK
        char sha256
        varchar sensitivity
        varchar security_status
        varchar storage_path "internal"
        bool is_deleted
    }
```

</details>

## 4. Data Flow Diagram (Level 1)

Five processes and five data stores. Every process writes to the activity log (D3). Monitoring (process 4) reads D3 and produces events and alerts, and it can lock accounts in D1.

![4. Data Flow Diagram (Level 1)](figures/04-data-flow.png)

<details><summary>Mermaid source</summary>

```mermaid
flowchart LR
    U["User"]
    A["Administrator"]
    P1(("1. Authenticate"))
    P2(("2. Predict persona"))
    P3(("3. Manage files"))
    P4(("4. Monitor and detect"))
    P5(("5. Review alerts"))
    D1[("D1 Users")]
    D2[("D2 Predictions and models")]
    D3[("D3 Activity log")]
    D4[("D4 Events and alerts")]
    D5[("D5 File metadata")]
    S1[["Private storage"]]
    U -- "credentials" --> P1
    P1 -- "tokens" --> U
    P1 <--> D1
    U -- "customer profile" --> P2
    P2 -- "persona, certainty" --> U
    P2 <--> D2
    U -- "file, sensitivity" --> P3
    P3 -- "file or denial" --> U
    P3 <--> D5
    P3 <--> S1
    P1 -- "sign-in outcome" --> D3
    P2 -- "prediction record" --> D3
    P3 -- "upload, download, denial" --> D3
    D3 --> P4
    P4 -- "events and alerts" --> D4
    P4 -- "account lock" --> D1
    D4 --> P5
    A -- "acknowledge, resolve" --> P5
    P5 -- "alert queue" --> A
```

</details>

## 5. Authentication Flow

JWT with two tokens. The short-lived access token is held in memory. The refresh token is in an HttpOnly cookie and is rotated on every use. The flow shows lockout after repeated failures and reuse detection for stolen refresh tokens.

![5. Authentication Flow](figures/05-authentication-flow.png)

<details><summary>Mermaid source</summary>

```mermaid
sequenceDiagram
    participant B as Browser (React)
    participant A as Auth API
    participant D as Database
    participant E as DLP engine
    B->>A: POST /auth/login {identifier, password}
    A->>D: find user by username or email
    alt account locked
        A-->>B: 403 ACCOUNT_LOCKED
    else wrong password or unknown user
        A->>D: ActivityLog LOGIN_FAILED
        A->>E: on_failed_login
        E-->>D: lock account after 5 failures, alert
        A-->>B: 401 AUTHENTICATION_FAILED
    else valid
        A->>D: ActivityLog LOGIN
        A-->>B: 200 access token in body + refresh token in HttpOnly cookie
    end
    Note over B: access token kept in memory only
    B->>A: API call with Bearer access token
    A-->>B: 401 when the access token expires
    B->>A: POST /auth/token/refresh (cookie)
    alt valid refresh token
        A->>D: blacklist old refresh token
        A-->>B: new access token + rotated cookie
    else already-used token presented again
        A->>E: on_token_reuse
        E-->>D: revoke every session, alert
        A-->>B: 401 TOKEN_INVALID
    end
    B->>A: POST /auth/logout
    A->>D: blacklist refresh token
    A-->>B: cookie cleared
```

</details>

## 6. Persona Prediction Flow

Training happens offline and produces an immutable, versioned model. Prediction loads the active version once and assigns the nearest centroid. It reports an assignment certainty (1 − d₁/d₂), not a probability.

![6. Persona Prediction Flow](figures/06-persona-prediction-flow.png)

<details><summary>Mermaid source</summary>

```mermaid
flowchart TB
    subgraph Offline["Offline training (manage.py train_persona_model)"]
        R["Kaggle CSV"] --> C["Clean: duplicates, missing, invalid, IQR outliers"]
        C --> F["Derive features: age, income, spending score, activity frequency"]
        F --> S["StandardScaler"]
        S --> K["K-Means for k = 2..10<br/>elbow + silhouette"]
        K --> CH["Choose k, fit final model"]
        CH --> L["Name personas from centroid spending band"]
        L --> V["Save versioned artifacts<br/>model, scaler, metadata, plots"]
        V --> REG["Register ModelVersion + PersonaLabels"]
    end
    subgraph Online["Online prediction (POST /api/predictions/)"]
        I["User input"] --> VAL["Validate ranges"]
        VAL --> AM["Load active model once (cached)"]
        AM --> SC["Scale with saved scaler"]
        SC --> NC["Nearest centroid"]
        NC --> CT["Assignment certainty = 1 - d1/d2"]
        CT --> LB["Look up persona label"]
        LB --> SAVE["Store prediction, update profile, log activity"]
        SAVE --> OUT["Persona, certainty, recommendations"]
    end
    REG -. "activate" .-> AM
```

</details>

## 7. Data Leakage Prevention Flow

Every rule follows the same pipeline: record, count in the window, compare to the threshold, apply the cooldown, then create an event, act, and raise an alert.

![7. Data Leakage Prevention Flow](figures/07-dlp-flow.png)

<details><summary>Mermaid source</summary>

```mermaid
flowchart TD
    A["Action: sign-in, download, upload, export, rejected request, token refresh"] --> B["Write append-only ActivityLog"]
    B --> C{"Rule enabled?"}
    C -- no --> Z["Done"]
    C -- yes --> D["Count matching actions in the rule window"]
    D --> E{"Threshold reached or policy violated?"}
    E -- no --> Z
    E -- yes --> F{"Same rule and subject inside cooldown?"}
    F -- yes --> G["Increase hit count on existing event"] --> Z
    F -- no --> H["Create SecurityEvent, raise activity severity"]
    H --> I{"Action"}
    I -- "lock" --> J["Lock account"]
    I -- "revoke" --> K["Revoke all sessions"]
    I -- "block" --> L["Request refused 403"]
    I -- "alert" --> M["Create Alert"]
    J --> M
    K --> M
    L --> M
    M --> N["Admin acknowledges, then resolves with a note"]
    N --> O["Linked event closed"]
```

</details>

## 8. Activity Monitoring Flow

Semantic actions are logged by services. Rejected requests are logged by middleware, skipping expired tokens. An hourly job compares each user's latest hour with their own baseline.

![8. Activity Monitoring Flow](figures/08-activity-monitoring-flow.png)

<details><summary>Mermaid source</summary>

```mermaid
sequenceDiagram
    participant C as Client
    participant MW as Monitoring middleware
    participant V as View and service
    participant L as ActivityLog
    participant E as DLP engine
    participant S as Hourly scheduler
    C->>MW: request
    MW->>V: forward
    alt handled request
        V->>L: record_activity (semantic action, redacted metadata)
        V->>E: evaluate relevant rule
    else rejected with 401, 403 or 429
        V-->>MW: error response
        MW->>L: UNAUTHORIZED_REQUEST (skips expired tokens)
        MW->>E: on_unauthorized_request
    end
    MW-->>C: response
    S->>E: run_behavior_analysis
    E->>L: user's last hour vs own 14-day baseline
    E-->>E: z-score >= threshold raises ABNORMAL_ACTIVITY
```

</details>

## 9. File Security Flow

Uploads pass content checks and a leak check before storage. Downloads pass a policy check, a quarantine/pause check and an integrity check before being streamed.

![9. File Security Flow](figures/09-file-security-flow.png)

<details><summary>Mermaid source</summary>

```mermaid
flowchart LR
    subgraph Upload
        direction TB
        U1["Upload request"] --> U2{"Size, extension, magic bytes,<br/>Office structure, text encoding"}
        U2 -- "fail" --> U3["415 or 413, log, suspicious-upload alert"]
        U2 -- "pass" --> U4["SHA-256 fingerprint"]
        U4 --> U5{"Same content already stored<br/>with higher sensitivity?"}
        U5 -- "yes" --> U6["403 blocked, alert"]
        U5 -- "no" --> U7["Store as random name outside web root"]
        U7 --> U8["Metadata row, log FILE_UPLOAD"]
    end
    subgraph Download
        direction TB
        D1["Download request"] --> D2{"Policy: owner, admin,<br/>or open sensitivity?"}
        D2 -- "no" --> D3["403 blocked, HIGH or CRITICAL alert"]
        D2 -- "yes" --> D4{"Quarantined or downloads paused?"}
        D4 -- "yes" --> D5["403 refused"]
        D4 -- "no" --> D6{"Path inside storage and<br/>checksum still matches?"}
        D6 -- "no" --> D7["Quarantine file, refuse"]
        D6 -- "yes" --> D8["Log FILE_DOWNLOAD, run download rules"]
        D8 --> D9["Stream as attachment, nosniff, no-store"]
    end
```

</details>
