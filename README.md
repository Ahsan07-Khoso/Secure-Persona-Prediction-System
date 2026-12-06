# Secure Persona Prediction and Data Leakage Prevention System

A full-stack BSCS Final Year Project (Mehran UET, Jamshoro). It combines two things:

1. **Persona prediction.** A K-Means model trained on real customer data segments customers into
   spending personas.
2. **Data leakage prevention (DLP).** Authentication, role-based access, an append-only activity
   log, protected file storage, and a rule-based detection engine that blocks policy violations and
   raises alerts for administrators to review.

Version 2 adds AES-256 encryption at rest, attribute-based access control, email verification and
email alerts to administrators, two-factor authentication, Google/Facebook/GitHub sign-in, an
explainable risk score with PDF/CSV reports, a supervised-model comparison, an offline chatbot, and
a one-container deployment to a free host with your own domain.

Version 3 completes every item of the original NevonProjects specification (protected persona view by
cluster number and password, recommendations as a text file, sending files to other users with an
inbox, Linear Regression) and makes the system a **multi-company platform**. One deployment serves many
organisations, each isolated, with its own branding, invitations, security policy and administrators.

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, Recharts, Lucide |
| Backend | Python, Django 5, Django REST Framework, SimpleJWT, drf-spectacular, django-filter |
| Database | MySQL 8 (SQLite in-memory for the test suite) |
| Machine learning | pandas, NumPy, scikit-learn (StandardScaler, K-Means, Random Forest, Decision Tree), joblib, matplotlib |
| Security | cryptography (AES-256-GCM), TOTP 2FA (RFC 6238), OAuth 2.0 + PKCE, reportlab (PDF reports) |
| Deployment | Docker (multi-stage), Render + Aiven MySQL + Brevo email (free tier), or Nginx + Gunicorn + systemd |

## Documentation

| Document | Contents |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Requirements analysis, design decisions, architecture, ERD, API design |
| [`docs/DIAGRAMS.md`](docs/DIAGRAMS.md) | The 9 FYP diagrams (PNG + editable Mermaid source) |
| [`docs/API.md`](docs/API.md) | Endpoint reference (interactive version at `/api/docs/`) |
| [`docs/ML_DATA_SPEC.md`](docs/ML_DATA_SPEC.md) · [`DATASET_REPORT.md`](docs/DATASET_REPORT.md) · [`ML_MODEL_REPORT.md`](docs/ML_MODEL_REPORT.md) | Dataset, cleaning, features, training results, choice of k |
| [`docs/SECURITY_ENGINE.md`](docs/SECURITY_ENGINE.md) | DLP engine, activity monitoring, protected files |
| [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md) | Security checklist with evidence |
| [`docs/FRONTEND.md`](docs/FRONTEND.md) | Design system, page→API map, API contract |
| [`docs/FEATURES_V3.md`](docs/FEATURES_V3.md) | Version 3: specification coverage, multi-company platform, file sharing, protected persona, Linear/Logistic Regression; viva notes |
| [`docs/FEATURES_V2.md`](docs/FEATURES_V2.md) | Version 2: encryption, ABAC, email, 2FA, social sign-in, risk, chatbot; setup and viva notes |
| [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) | Free cloud deployment with your own domain, Docker Compose, Ubuntu VPS |
| [`docs/VIVA_NOTES.md`](docs/VIVA_NOTES.md) | Answers to the expected viva questions |
| [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) | Step-by-step presentation demo |

## Features

- **Accounts:**
  - Registration with a password-strength policy; sign-in by username or email.
  - JWT access token held in memory; refresh token in an HttpOnly, SameSite=Strict cookie, rotated
    and blacklisted.
  - Logout, profile editing, password change (which signs out other sessions).
- **Roles:** User and Admin. Every permission is enforced on the server; the admin panel manages
  users, roles, deactivation and unlocking.
- **Persona prediction:**
  - Versioned K-Means model (k = 5) trained on the Kaggle *Customer Personality Analysis* dataset.
  - Honest evaluation: elbow method, silhouette, Davies–Bouldin, stability. Each prediction reports
    an assignment certainty (not a probability).
  - Persona names are stored in the database, so administrators can rename them without retraining.
  - Prediction history with filters and CSV export.
- **Activity monitoring:** an append-only audit trail with passwords and tokens redacted, plus
  automatic logging of rejected requests. Per-user behaviour indicators and an anomaly score against
  each user's own baseline.
- **Data leakage prevention:** 10 admin-configurable detection rules covering:
  - failed sign-in lockout,
  - unauthorised request bursts,
  - refresh-token theft,
  - bulk export,
  - denied confidential access,
  - highly-confidential access audit,
  - excessive downloads,
  - suspicious uploads,
  - abnormal activity.

  A cooldown folds repeats into one event.
- **Protected files:**
  - Magic-byte and structure validation, which rejects disguised executables, macros and fake
    Office files.
  - Storage outside the web root under random names, with an access policy by sensitivity
    (Public, Internal, Confidential, Highly confidential).
  - A **re-classification leak check**: a confidential file can't be re-uploaded as public.
  - A SHA-256 integrity check with quarantine on every download, and soft delete.
- **Alerts:** severity and status workflow (New → Acknowledged → Resolved, with a required note),
  with linked security events closed automatically.
- **Dashboards:** role-scoped stat cards, six charts, recent activity and alerts, and dark mode.
- **API:** consistent JSON envelope, standard error codes, pagination, filtering, Swagger/ReDoc.

**Added in version 2** (details in [`docs/FEATURES_V2.md`](docs/FEATURES_V2.md)):

- **Email verification on sign-up**: the account can't sign in until the emailed link is opened;
  resend and password-reset-by-email flows.
- **Email alerts to administrators** for every new HIGH/CRITICAL alert, and security notices to users
  (locked account, password changed, sign-in from a new place). Every email is logged.
- **Sign in with Google, Facebook or GitHub** (OAuth 2.0 authorization code flow, PKCE for Google).
- **Two-factor authentication** (authenticator app + single-use recovery codes) and a
  **sessions page** to sign out other devices.
- **AES-256-GCM encryption at rest** for every protected file (per-file keys wrapped by a master key;
  tampering is detected and the file quarantined).
- **Attribute-based access**: department + clearance on users, department on files, on top of roles.
- **Explainable risk score** (0–100) per user, and downloadable **PDF/CSV security reports**.
- **Supervised comparison**: Logistic Regression (99.0%), Random Forest (95.1%), Decision Tree (94.3%)
  and the specification's Linear Regression (41.0%) reproducing the K-Means personas, with feature importances.
- **Offline security chatbot**: answers questions about the system and the user's own data, runs
  on the server with no external AI service.

**Added in version 3** (details in [`docs/FEATURES_V3.md`](docs/FEATURES_V3.md)):

- **Multi-company platform**: isolated organisations on one deployment. Company sign-up, invite
  links/codes, personal email invitations, company email domains, branding (name, colour, logo),
  seat limits and plans, suspension, and a platform-operator console.
- **Company security policy**: required two-factor authentication (enforced on every API call),
  default clearance, log retention (`apply_retention`), and per-company detection-rule settings.
- **Send files to other users**: a policy-checked share dialog (clearance, department, highly
  confidential rules) with expiry, download limits, revocation, read receipts, an inbox, email
  notification, an admin audit view, and new `SHARE_POLICY_VIOLATION` / `EXCESSIVE_SHARING` rules.
- **Protected persona view**: cluster number + password (step-up authentication), audited.
- **Recommendations text file**: download, or save as an encrypted file and share it.

## Project structure

```text
Secure-Persona-Prediction-System/
├── frontend/          React app (src/api, context, components, pages, routes, layouts)
├── backend/
│   ├── config/        settings (base/dev/prod/test), urls
│   ├── common/        envelope, errors, pagination, permissions, CSV safety, seed_demo
│   ├── accounts/      custom user, auth + user-management APIs
│   ├── personas/      model versions, persona labels, activation
│   ├── predictions/   prediction API, history, export
│   ├── ml_models/     preprocess, training, predictor, dataset profiles, saved_models/
│   ├── activity/      audit log, monitoring middleware, activity API
│   ├── data_protection/ DLP engine, rules, security events, behaviour analysis
│   ├── alerts/        alert workflow
│   ├── files/         validation, private storage, access policy, file API
│   ├── dashboard/     aggregations
│   └── recommendations/
├── deploy/            nginx.conf, gunicorn.conf.py, systemd units
└── docs/              documentation, diagrams, figures
```

## Installation (development)

**Prerequisites:** Python 3.11+, Node.js 20+, MySQL 8.

### 1. Database

```sql
CREATE DATABASE secure_persona_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'spp_user'@'localhost' IDENTIFIED BY '<choose-a-strong-password>';
GRANT ALL PRIVILEGES ON secure_persona_db.* TO 'spp_user'@'localhost';
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
copy .env.example .env            # Windows   (macOS/Linux: cp .env.example .env)
```

Edit `backend/.env`:

- Set `SECRET_KEY` and `JWT_SIGNING_KEY`. Generate each with
  `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
- Set the `DB_*` values.

Then run:

```bash
python manage.py makemigrations         # creates migrations for every app
python manage.py migrate                # also seeds the 10 detection rules and starter recommendations
python manage.py register_persona_model # registers and activates the trained model that ships in saved_models/
python manage.py createsuperuser        # your first administrator
python manage.py runserver
```

In development, emails (verification links, alerts) are printed in the `runserver` terminal
(`EMAIL_PROVIDER=console`). To send real email, see "Email" in `backend/.env.example`.

**Real email with Gmail:** turn on 2-Step Verification on the Google account, create an App Password at
<https://myaccount.google.com/apppasswords>, then in `backend/.env` set `EMAIL_PROVIDER=smtp`,
`EMAIL_HOST_USER=<that gmail address>`, `EMAIL_HOST_PASSWORD=<16 letters, no spaces>` and
`DEFAULT_FROM_EMAIL=Secure Persona <that gmail address>`. Restart `runserver`, then check it:

```bash
python manage.py check_email                       # settings + SMTP login, explains any failure
python manage.py check_email --to someone@gmail.com
```

The command never prints the password. It tells apart a wrong App Password (535), a connection
closed during login (usually an antivirus mail shield, or Gmail pausing logins after failed attempts)
and a blocked port (try `EMAIL_PORT=465`, `EMAIL_USE_SSL=True`, `EMAIL_USE_TLS=False`).

**Upgrading an existing development database from version 1 or 2?** The models changed. The simplest
path is a fresh database: drop and re-create the MySQL database (or delete `db.sqlite3`), delete
any old `*/migrations/0*.py` files, then run the commands above again (and `seed_demo`).

API: `http://127.0.0.1:8000/api/`. Swagger: `/api/docs/`. ReDoc: `/api/redoc/`. Health: `/api/health/`.

### 3. Frontend

```bash
cd frontend
npm install
copy .env.example .env            # VITE_API_BASE_URL=/api
npm run dev                       # http://localhost:5173 (proxies /api to Django)
```

### 4. Optional: demo data for the presentation

```bash
python manage.py seed_demo --password "<a strong password>"
```

This creates `demo_admin` and four users, 30 days of history, predictions, files, and five real
security scenarios detected by the engine. See [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

### 5. Scheduled behaviour analysis

Run `python manage.py run_behavior_analysis` every hour (Windows Task Scheduler, cron, or the
systemd timer in `deploy/`). It drives the abnormal-activity rule. Every other rule runs during
requests.

## Machine learning

```bash
python manage.py train_persona_model --activate          # retrain (needs the Kaggle CSV in ml_models/data/raw/)
python manage.py train_persona_model --k 3 --activate    # force a different number of personas
python -m ml_models.inspect_dataset --data ml_models/data/raw/marketing_campaign.csv --out ../docs/DATASET_REPORT.md
```

Every run creates an immutable version folder with the model, scaler, metadata (including the full
k sweep), cleaning report, cluster profile, and elbow and silhouette plots. Results and the reasoning
behind k = 5 are in [`docs/ML_MODEL_REPORT.md`](docs/ML_MODEL_REPORT.md).

## Testing

```bash
cd backend && pytest                 # 350+ test cases (in-memory SQLite, no MySQL needed)
cd frontend && npm test              # 39 test cases (Vitest + Testing Library)
cd frontend && npm run build         # strict TypeScript + production build
```

The backend suite covers:

- authentication, token rotation and reuse;
- role checks and object-level access;
- predictions and model management;
- every DLP rule, including thresholds, cooldowns, locks and revocation;
- behaviour baselines;
- file validation, policy, integrity and quarantine;
- the alert workflow;
- dashboard scoping and N+1 query guards;
- the response envelope;
- the demo seeder;
- a check that no model change is missing a migration;
- version 2: encryption round-trips and tamper detection, ABAC decisions, email verification,
  password reset, 2FA (including code replay), session revocation, social sign-in account linking,
  admin alert emails, risk scores, reports, the chatbot's intents and permissions, and the model
  comparison API.

### Verification status

This project was built in a sandbox **without network access**, so Django, MySQL and the npm
packages could not be installed there. What was verified in the sandbox:

| Check | Result |
|---|---|
| ML training on the real dataset, predictor vs scikit-learn agreement | ✔ 24/24 ML tests, 100% agreement on 2,023 rows |
| File validation and storage (pure Python) | ✔ 34/34 |
| Log redaction | ✔ 3/3 |
| Frontend logic tests (validation, formatting, errors, forms) | ✔ 25/25 |
| Frontend strict TypeScript over all app code | ✔ 0 errors (against local type stubs) |
| Frontend bundle (esbuild, all pages code-split) | ✔ |
| Frontend ↔ backend contract: every API call has a route, every UI field exists in the serializer | ✔ 44/44 calls, 0 missing fields |
| All 9 diagrams render | ✔ |
| Version 2, Django-free tests (encryption, TOTP, OAuth parsing, risk, report rendering, chatbot NLU, model comparison) | ✔ 96/96 |
| Version 2 frontend, strict TypeScript against local stubs | ✔ 0 errors in project code |
| Version 3: supervised comparison incl. Linear/Logistic Regression on the real data; chatbot NLU (36 cases) | ✔ |
| Version 3 frontend, strict TypeScript against local stubs | ✔ 0 errors in project code |
| Version 3 Django tests (tenancy isolation, company sign-up, invitations, 2FA policy, suspension, sharing, protected persona, recommendation file) | written; run `pytest` locally |

**Still to verify on a machine with network access:**

- the Django test suite (about 180 cases),
- `makemigrations` / `migrate` on MySQL,
- `npm run build` with the real dependency types,
- the component tests,
- a visual check.

## Environment variables

| Variable | Purpose |
|---|---|
| `SECRET_KEY`, `JWT_SIGNING_KEY` | Django and token signing keys (required; never commit) |
| `DEBUG` | `True` only in development |
| `ALLOWED_HOSTS`, `FRONTEND_URL` | Host allow-list; the origin allowed for CORS and refresh |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | MySQL connection |
| `TRUSTED_PROXY_COUNT` | `0` in development, `1` behind Nginx (IP logging and rate limits) |
| `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS` | Token lifetimes (15 min / 7 days) |
| `FILE_UPLOAD_MAX_MB`, `PROTECTED_FILES_ROOT` | Upload limit; private storage folder outside the web root |
| `ENABLE_DJANGO_ADMIN`, `EXPORT_MAX_ROWS` | Django admin site (off in production by default); CSV export ceiling |
| `FILE_ENCRYPTION_KEY` | 32-byte master key for file encryption (`python manage.py generate_encryption_key`) |
| `EMAIL_PROVIDER`, `BREVO_API_KEY`, `EMAIL_HOST_*`, `EMAIL_PORT`, `EMAIL_USE_TLS`/`EMAIL_USE_SSL`, `DEFAULT_FROM_EMAIL` | Email: `console`, `smtp` (e.g. Gmail app password) or `brevo` |
| `REQUIRE_EMAIL_VERIFICATION`, `ALERT_EMAIL_MIN_SEVERITY`, `ALERT_EMAIL_EXTRA_RECIPIENTS` | Sign-up verification; which alerts are emailed to admins |
| `GOOGLE_*`, `FACEBOOK_*`, `GITHUB_*` (`_CLIENT_ID`, `_CLIENT_SECRET`) | Social sign-in (a provider without keys shows no button) |
| `DATABASE_URL`, `DB_SSL_CA`, `DB_SSL_CA_PEM` | Hosted MySQL connection string and its TLS certificate |
| `SERVE_FRONTEND` | Django also serves the built React app (single-container deployment) |
| `SIGNUP_REQUIRES_ORGANIZATION`, `ALLOW_ORGANIZATION_SIGNUP`, `INVITATION_DAYS` | Multi-company sign-up rules |
| `VITE_API_BASE_URL` (frontend) | `/api` |

Every variable is described in [`backend/.env.example`](backend/.env.example).

## Deployment

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). Three options:

- **Free with your own domain**: `render.yaml` + `Dockerfile` on Render, Aiven free MySQL, Brevo
  email, and two DNS records for the domain.
- **Docker Compose** (`docker compose up -d --build`): app + MySQL with persistent volumes.
- **Ubuntu VPS**: Gunicorn behind Nginx (`deploy/nginx.conf`), systemd service and hourly timer.

## Team

Fatima Shaikh (22BSCS014), Mah e Rukh (22BSCS010), Ahsan Khoso (22BSCS007).
Supervisor: Prof. Rizwan Badar Baloch.

Dataset: *Customer Personality Analysis* (Kaggle). Check the dataset page for its licence before
redistributing the CSV.
