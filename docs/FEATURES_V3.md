# Version 3: specification coverage and multi-company platform

Version 3 does two things:

1. It closes every gap against the original project specification (NevonProjects, *Secure Persona
   Prediction and Data Leakage Prevention System using Python*).
2. It turns the system into a **multi-company (multi-tenant) platform**: one deployment can serve
   many organisations, each fully isolated from the others.

## 1. Specification coverage

| Specification item (NevonProjects) | Where it is in this project |
|---|---|
| Registration with name, email, phone, age, gender, username, password | Sign-up page, with email verification (v2) |
| Login with username and password | Login page (also email, 2FA, Google/Facebook/GitHub) |
| Enter age, gender, income, spending score to predict a cluster | **Predict persona** (adds purchase activity, a real feature of the dataset) |
| Enter the detected **cluster number and password** to see the persona | **My Persona** page (`POST /api/personas/reveal/`): step-up authentication, audited, counts towards lockout |
| Product **recommendations generated in a text file** | **Download recommendations (.txt)** on the prediction result and in history (`GET /api/predictions/<id>/recommendations-file/`) |
| The user can **send the file to other users** | **Share** on My Files: pick colleagues, message, expiry, download limit (`POST /api/files/<id>/share/`) |
| Recipients **view the received data** | **Shared files → Shared with me** inbox, plus an email notification |
| K-Means clustering | The production persona model (k = 5, real Kaggle data) |
| **Linear Regression** | Included in the model comparison, with the reason it scores lowest (below) |
| HTML, CSS, JavaScript front end | React + TypeScript (compiles to HTML/CSS/JS) |
| Python, Django, MySQL | Django 5 + DRF, MySQL 8 |

The original specification has only a user module and doesn't describe how data leakage is prevented.
This project adds the security side as well: the detection engine, alerts, encryption, access policy,
audit trail and administrator tools.

## 2. Sending files to other users (the data leakage prevention core)

Sharing is where data leaks happen, so every share passes the data protection policy
(`files/policy.py::share_decision`):

| Check | Why |
|---|---|
| Recipient is in the same company, active, and not the sender | Data never leaves the organisation |
| Recipient's clearance ≥ the file's level (Public 0, Internal 1, Confidential 2) | The same rule as opening the file directly |
| A department-restricted file goes only to that department (unless an admin shares it) | Attribute-based access |
| Highly confidential files: only an administrator may share them, and only with Confidential clearance | Crown-jewel data |

- **All or nothing.** If any recipient fails the check, nothing is shared. The attempt becomes a
  blocked `DATA_LEAK_ATTEMPT` security event with a HIGH alert, emailed to the company's admins.
  A leak can't hide inside a batch.
- **Checked again at every download.** If the recipient later moves department or loses clearance,
  the next download is refused.
- **Limits.** An optional expiry (1–365 days) and a download limit (1–100), both enforced on the server.
- **Revocation.** The sender or an admin can withdraw access at any time.
- **Read receipts.** The sender sees when the file was first opened and how many times it was downloaded.
- **Excessive sharing.** A new rule, `EXCESSIVE_SHARING`, alerts when one person shares more than 15
  files an hour (a typical pattern before someone leaves with data). Admins can tune it.
- **Audit.** Admins see **All sharing (audit)**: who sent what to whom, and whether it was opened.

## 3. Password-protected persona view

On **My Persona**, the user enters the cluster number from their prediction and re-enters their
password. This is **step-up authentication**, also used by banks before showing sensitive data:

- someone at an unlocked computer still can't read the persona;
- a wrong password counts as a failed sign-in, so five wrong attempts lock the account (this page
  can't be used to guess a password);
- every view is recorded (`PERSONA_VIEW` in the activity log);
- accounts that sign in only through Google/Facebook/GitHub have no password, so they confirm with
  their 2FA code instead.

## 4. Recommendations text file

From any prediction:

- **Download recommendations (.txt)** gives a formatted report (inputs, cluster, persona, certainty,
  recommendations). It is recorded as a data export, so the bulk-export rule applies.
- **Save to my files** stores the same report as an encrypted protected file. From there it can be
  shared with colleagues, which is the specification's "send the file to other users" flow.

## 5. Linear Regression and the full model comparison

The comparison was re-run on the real data (2,023 customers, stratified 80/20 split plus 5-fold
cross-validation):

| Model | Test accuracy | Macro F1 | 5-fold CV |
|---|---|---|---|
| Majority-class baseline | 27.2% | 0.085 | 27.1% |
| **Linear Regression (rounded)**, the specification's method | **41.0%** | 0.406 | 40.1% |
| Decision Tree (depth 4, explainable) | 87.9% | 0.865 | 89.9% |
| Decision Tree | 94.3% | 0.938 | 94.3% |
| Random Forest | 95.1% | 0.946 | 96.3% |
| **Logistic Regression** | **99.0%** | **0.990** | **98.5%** |

How to explain it in the viva:

- **Linear Regression is the wrong tool for this job.** It predicts a *number*, but cluster numbers
  are *categories*: persona 3 isn't "three times" persona 1. Rounding a regression line to the
  nearest cluster number gets only 41%. It's included because the specification names it, and the
  result shows why it shouldn't be used.
- **Logistic Regression is the correct linear model and wins with 99%.** K-Means assigns each customer
  to the nearest centre, which splits the scaled feature space with straight boundaries (Voronoi
  cells). A linear classifier on the same scaled features can draw exactly those boundaries.
- **This measures agreement with K-Means, not real-world accuracy**, because the dataset has no
  persona labels. K-Means stays the production model.

## 6. Multi-company platform (multi-tenancy)

### Concepts

| Term | Meaning |
|---|---|
| **Organisation (company)** | An isolated workspace: its own people, files, shares, predictions, alerts, security events, logs, emails and rule settings |
| **Company administrator** | `role = ADMIN` inside a company. Full control of that company and no visibility outside it |
| **Platform operator** | A superuser who belongs to no company (created by `createsuperuser` or `bootstrap_admin`). Sees every company and can suspend them, change plans and seat limits, and manage the shared persona model |

### How isolation works (`common/tenancy.py`)

- Every company-owned row stores `organization_id`. **One helper**, `tenant_filter(queryset, user)`,
  restricts every list, detail, report, chart, risk ranking and chatbot answer to the viewer's company.
- Another company's records return **404, not 403**, so their existence isn't revealed.
- Defence in depth: the file policy checks the company again (`can_view`, `can_modify`, `can_share`),
  and alert emails go only to the admins of the company where the alert happened.
- The shared ML model is platform-wide and read-only for company admins.

### Joining a company

| Way | How |
|---|---|
| Company **invite link or code** | Admin: **Organization → How people join**; it can be replaced if it leaks |
| **Personal email invitation** | Admin: **Organization → Invite by email**. Single use, expires in 7 days, works only for that address, can grant the admin role, and verifies the email |
| **Company email domain** | Admin lists domains (e.g. `acme.com`) and enables domain sign-up. Public providers (gmail.com, …) are refused. Also used for Google/Facebook/GitHub sign-up |
| **Register a new company** | `/register-company`: creates the company and its first administrator (self-service) |

`SIGNUP_REQUIRES_ORGANIZATION=True` (default) makes self-registration require one of these.
`ALLOW_ORGANIZATION_SIGNUP=False` restricts company creation to platform operators.

### Company policy (Organization page)

- **Branding:** name, colour and logo (PNG/JPEG only; the bytes are checked, and SVG is refused
  because it can carry scripts). Shown in the sidebar, the header, the invite page and emails.
- **Require two-factor authentication:** enforced on every API call. Members without 2FA can only
  reach the endpoints needed to turn it on (`MFA_SETUP_REQUIRED`); the app sends them to Settings.
- **Default clearance** for new members.
- **Log retention** (30–3650 days), applied by `python manage.py apply_retention` (run it daily).
- **Seat limit and plan** (Free / Business / Enterprise), set by the platform operator.
- **Suspension:** a suspended company's members are signed out immediately and can't sign in. No
  data is deleted.

### Detection rules per company

Rules are **copy-on-write**: when a company admin tunes a rule, the company gets its own copy and the
platform default stays unchanged for everyone else. The Rules page shows *Customised for your company*.

## 7. New API endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/organizations/signup/` | Register a company + first admin |
| GET | `/api/organizations/lookup/?invite=` | Company name/branding for an invite (public) |
| GET/PATCH | `/api/organizations/current/` | My company (admins: full settings) |
| POST | `/api/organizations/current/invite-code/` | Replace the invite link/code |
| GET/POST | `/api/organizations/current/invitations/` | Email invitations |
| DELETE | `/api/organizations/current/invitations/<id>/` | Cancel an invitation |
| GET/PATCH | `/api/organizations/platform/` · `/<id>/` | Platform operators: all companies |
| GET | `/api/organizations/platform-summary/` | Platform usage |
| POST | `/api/files/<id>/share/` | Send a file to colleagues |
| GET | `/api/files/shares/?box=received\|sent\|all` | Inbox, sent items, admin audit |
| POST | `/api/files/shares/<id>/revoke/` | Withdraw access |
| GET | `/api/files/shares/<id>/download/` | Recipient download (limits and policy re-checked) |
| GET | `/api/files/colleagues/?search=` | People in my company (share dialog) |
| POST | `/api/personas/reveal/` | Protected persona view (cluster number + password) |
| GET/POST | `/api/predictions/<id>/recommendations-file/` | Download the .txt, or save it as a protected file |

## 8. Trying it locally

```bash
cd backend
# Version 3 adds models, so start from a fresh database (see README "Upgrading"):
python manage.py makemigrations && python manage.py migrate
python manage.py register_persona_model
python manage.py createsuperuser                 # the platform operator
python manage.py seed_demo --password "Demo-Pass-2026" --admin-email you@gmail.com
python manage.py runserver
```

The demo creates **Demo Corp** (`demo_admin`, ayesha, bilal, hamza, sana) and **Globex Ltd**
(`globex_admin`, zara). Things to show:

1. **Isolation.** As `globex_admin`, open Users, Files and Alerts: none of Demo Corp's data is
   visible. As the superuser, open **Platform** to see both companies.
2. **Sharing.** As ayesha, open **Shared files → Shared by me**: the survey sent to sana. As sana,
   open **Shared with me** and download it. As `demo_admin`, open **Alerts**: *Blocked attempt to
   share data* (ayesha → bilal, confidential Sales report).
3. **Protected persona.** As any user, open **My Persona**, enter the cluster number and password.
4. **Recommendations file.** Make a prediction, download the .txt, then **Save to my files** and share it.
5. **Join by invite.** As `demo_admin`, open **Organization**, copy the invite link, open it in a
   private window and register.
6. **Required 2FA.** In **Organization → Security policy**, require 2FA, then sign in as a user: the
   app sends them to Settings until 2FA is on.

## 9. Expected viva questions

**How do you stop one company seeing another's data?** Every company-owned row carries
`organization_id`, and every query goes through one helper (`tenant_filter`). That's one place to
review instead of dozens. Another company's records return 404 so their existence isn't revealed,
the file policy re-checks the company, and alert emails go only to that company's admins. The tests
in `organizations/tests/test_tenancy.py` prove each of these.

**Why a shared database instead of one database per company?** It is cheaper to run, there is one
migration path, and it is the model most SaaS products use. The trade-off is that isolation depends
on the code, which is why it lives in one helper with dedicated tests. A company that needs
physical separation can run its own copy (Docker option in DEPLOYMENT.md).

**Can a user share a confidential file with someone who shouldn't see it?** No. The server checks
every recipient's clearance and department, refuses the whole share if one fails, records a blocked
data-leak attempt, alerts the admins, and checks again at each download.

**Why ask for the password again to show a persona?** Step-up authentication. A session left open
on a shared computer shouldn't reveal profiling data, and counting wrong passwords towards the
lockout stops the page being used to guess passwords.

**Why does Linear Regression score so low?** Cluster IDs are categories, not quantities. Logistic
Regression is the right linear model and reaches 99%, because K-Means boundaries are straight lines
in the scaled space.
