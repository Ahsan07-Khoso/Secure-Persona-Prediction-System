# Version 2: what was added, how it works, how to defend it

This completes the remaining objectives from the proposal (encryption at rest, attribute-based
access, supervised comparison, email alerts, deployment) and adds industry-standard account
security. Every feature is server-enforced, tested, and configurable from `backend/.env`.

## 1. Email verification on sign-up

**Flow.** Sign up → "check your email" page → the user opens the link → the email is verified and
they can sign in. Until then, sign-in returns `403 EMAIL_NOT_VERIFIED`, and the login page offers
**Resend verification email**.

- The link carries a token signed with Django's `signing` module. It is bound to the user ID **and
  the current email address**, so changing the email invalidates old links. It expires after
  `EMAIL_VERIFICATION_HOURS` (24 by default). No token is stored in the database.
- "Resend" and "forgot password" always give the same reply, whether or not the email exists. This
  prevents user enumeration.
- **Password reset** uses Django's `default_token_generator`. The token becomes invalid as soon as
  the password changes (single use) and after `PASSWORD_RESET_TIMEOUT`. Resetting signs out every
  session and emails a security notice.
- Changing the email in Settings un-verifies the account and sends a new link.
- Accounts created by an administrator or by `seed_demo` are verified already;
  `REQUIRE_EMAIL_VERIFICATION=False` turns the requirement off.

## 2. Email alerts to administrators

When the detection engine creates an alert of severity ≥ `ALERT_EMAIL_MIN_SEVERITY` (HIGH by
default), every active administrator receives an email. Extra inboxes come from
`ALERT_EMAIL_EXTRA_RECIPIENTS`, and admins can opt out in Settings. Each email contains the
severity, the rule, the user, the IP, the time and a button to the alert.

Users receive security notices when their account is locked, a stolen refresh token is detected,
their password or 2FA changes, or they sign in from an IP not seen in 30 days.

**Engineering details worth mentioning:**

- Emails are sent **after the database transaction commits** (`transaction.on_commit`) on a small
  background thread pool. A slow mail server never slows the request, and a rolled-back action
  never sends an email.
- A flood guard caps alert emails at `ALERT_EMAIL_MAX_PER_HOUR` (30); every alert is still visible
  in the app.
- Every message is recorded in `EmailLog` with its status (QUEUED/SENT/FAILED) and any error.
  Admins see it under **Risk & Reports → Email log**.
- Three interchangeable transports: `console` (development), `smtp` (e.g. Gmail with an App
  Password), and `brevo` (an HTTPS API, for hosts that block SMTP ports). Each message has an HTML
  and a plain-text version.

## 3. Sign in with Google, Facebook or GitHub

The OAuth 2.0 **authorization-code flow**, implemented directly (no third-party auth library), so
every step can be explained:

1. `GET /api/auth/social/<provider>/start/` creates a random `state` (and a PKCE verifier for
   Google). It stores them in a signed, HttpOnly, SameSite=Lax cookie limited to
   `/api/auth/social/`, then redirects to the provider.
2. The provider redirects back to `/callback/` with a `code`. The server checks that `state`
   matches (CSRF protection), exchanges the code server-to-server using the client secret (never
   exposed to the browser), and fetches the profile.
3. Account resolution:
   - an already-linked provider account signs in;
   - otherwise, if the provider says the **email is verified** and it matches an existing account,
     the provider is linked to that account;
   - otherwise a new USER account is created with that verified email.

   An unverified provider email is refused. This prevents an attacker from claiming someone else's
   account by registering that email with a provider.
4. The server sets the normal refresh cookie and redirects to `/auth/complete`. The React app then
   obtains an access token exactly as it does after a page reload. If the account has 2FA, the user
   goes to the 2FA step instead.

A provider appears on the login page only when its client ID and secret are configured. Admins see
linked providers in **Users**; users see them under Settings → Security.

## 4. Two-factor authentication and sessions

- **TOTP (RFC 6238)**, implemented in `accounts/totp.py` and tested against the RFC's test vectors.
  It works with Google Authenticator, Microsoft Authenticator, Authy and similar apps.
- Setup shows a QR code. The secret becomes active only after the user enters a valid code. The
  user then gets 8 **single-use recovery codes**, stored as hashes (like passwords).
- Sign-in with 2FA returns a 5-minute signed `mfa_ticket` instead of tokens. The second step
  accepts a TOTP code or a recovery code. **Replay protection**: the same 30-second code can't be
  used twice. Wrong codes count toward the same lockout as wrong passwords.
- Disabling 2FA requires the password (for accounts that have one) and a current code. Admins can reset 2FA for a user who lost
  their phone (audited).
- **Sessions**: every sign-in creates a `UserSession`, whose ID (`sid`) is embedded in the JWT. A
  custom authentication class rejects tokens of revoked sessions **immediately**, not just when the
  access token expires. Settings → Security lists devices (method, IP, browser, last active), with
  per-device sign-out and "sign out all other devices". Admins can sign a user out everywhere.

## 5. AES-256-GCM encryption at rest

Every uploaded protected file is encrypted before it touches the disk (`common/crypto.py`):

- **Envelope encryption.** Each file gets its own random 256-bit data key, which encrypts the file.
  The data key is itself encrypted ("wrapped") with the master key from `FILE_ENCRYPTION_KEY` and
  stored in the database row. Stealing the disk or the database alone reveals nothing.
- **Streaming format.** The file is encrypted in 64 KiB chunks, each with its own nonce and tag.
  The chunk index and a "last chunk" flag are authenticated, so reordering, truncating or editing
  any chunk is detected. Large files never need to fit in memory.
- **Integrity.** On download, a failed decryption (wrong key or tampered bytes) **quarantines** the
  file and raises an alert, alongside the existing SHA-256 check.
- `python manage.py generate_encryption_key` creates a key. `encrypt_existing_files` migrates
  files uploaded before version 2. Production refuses to start without a key.

## 6. Attribute-based access control (the CP-ABE objective)

Roles alone can't express "Finance documents are for Finance staff". Users now have a
**department** and a **clearance** (Public / Internal / Confidential), and files have an optional
**department**. A non-owner, non-admin may read a file only if:

```text
role allows the sensitivity level
AND (file.department is empty OR file.department == user.department)
AND sensitivity ≤ user.clearance          (Highly confidential: owner and admins only)
```

The decision function is pure (`files/policy.py::attribute_decision`) and returns the reason for a
denial. That reason is written to the security event, so the admin sees *why* access was refused.
Admins set department and clearance in **Users → Access**.

*Viva note:* full CP-ABE encrypts data under an attribute policy so that only keys with matching
attributes can decrypt. This project implements the same **policy model** as server-enforced ABAC
on top of AES-256 envelope encryption. That is the approach used in practice by enterprise DLP
products, because it allows instant revocation, which pure CP-ABE makes hard.

## 7. Explainable risk score and security reports

Each user gets a 0–100 risk score with a list of the factors behind it:

| Factor | Points |
|---|---|
| Security events in the last 30 days | LOW 4, MEDIUM 10, HIGH 20, CRITICAL 35. Halved every 7 days; repeats add up to ×2 |
| Open (unresolved) alerts | +5 each, up to +20 |
| Account currently locked | +15 |
| Failed sign-ins in the last 24 h | +2 each, up to +10 |
| Administrator without 2FA | +10 |
| 2FA enabled | −10 |

Bands: 0–19 LOW, 20–44 GUARDED, 45–69 ELEVATED, 70+ HIGH. It is a transparent, rule-based score
(no black box), so every number can be justified. Users see their own score in Settings; admins
see the ranking under **Risk & Reports**.

**Reports**: a PDF or CSV for the last 7/30/90 days, covering alert counts by severity and status,
the rules that fired most, the highest-risk users, and 2FA coverage. Downloads are audited and pass
through the bulk-export rule like any other export. Values that start with `=`, `+`, `-` or `@` are
neutralised in the CSV (spreadsheet formula injection).

## 8. Supervised model comparison

> Version 3 added Logistic Regression (99.0%) and the specification's Linear Regression (41.0%) to
> this comparison. See [FEATURES_V3.md §5](FEATURES_V3.md#5-linear-regression-and-the-full-model-comparison).

K-Means has no ground-truth labels, so the question is *"are the personas learnable and stable?"*
Supervised models were trained to reproduce the K-Means persona from the same four features
(stratified 80/20 split on 2,023 real customers, plus 5-fold cross-validation):

| Model | Test accuracy | Macro F1 | 5-fold CV accuracy |
|---|---|---|---|
| Majority-class baseline | 27.2% | 0.085 | 27.1% |
| Decision Tree (depth 4, explainable) | 87.9% | 0.865 | 89.9% |
| Decision Tree | 94.3% | 0.938 | 94.3% |
| **Random Forest** | **95.1%** | **0.946** | **96.3%** |

Random Forest feature importance: age 0.42, spending 0.29, activity 0.16, income 0.13.

*How to say it:* "Random Forest reproduces our K-Means personas with 95% accuracy on customers it
never saw, against a 27% baseline. So the segments are well-separated, not random. This measures
agreement with K-Means, not real-world truth, because the dataset has no persona labels. K-Means
stays in production; the depth-4 tree gives human-readable rules that explain the personas." The
charts and the confusion matrix are on the **Persona models** page (re-run there or with
`python manage.py compare_supervised_models`).

## 9. Offline security chatbot

A chat button on every page, including the home page for visitors. It runs **entirely on the
server**: no external AI service and no data leaves the system.

- **NLU**: TF-IDF over word and character-trigram features, with synonyms and light stemming, to
  pick the closest of about 50 example-backed intents. Below a similarity threshold (0.24)
  it says it isn't sure and suggests questions, instead of guessing.
- **Knowledge answers**: how personas, encryption, 2FA, lockout, alerts and so on work.
- **Data answers**, always restricted to what the asker may see:
  - "what is my persona", "my alerts", "my risk score", "my files", "my sessions";
  - inline prediction: *"predict age 38 income 75000 spending 82 activity 20"*;
  - admin-only: "security summary", "open critical alerts", "highest risk users",
    "locked accounts", "model accuracy", "admins without 2FA".

  Admin intents are checked against the role on the server, and a user asking them gets a polite
  refusal.
- Replies use a tiny markdown subset rendered as React elements, never as HTML (no XSS), and the
  endpoint is rate-limited.

## 10. Trying it locally

```bash
cd backend
python manage.py makemigrations && python manage.py migrate
python manage.py register_persona_model
python manage.py createsuperuser
python manage.py seed_demo --password "Demo-Pass-2026" --admin-email you@gmail.com
python manage.py runserver
```

- **Sign-up verification**: register at http://localhost:5173/register. With
  `EMAIL_PROVIDER=console`, the email (with its link) is printed in the `runserver` terminal.
  Open the link, then sign in.
- **Real email from your laptop**: set `EMAIL_PROVIDER=smtp`, `EMAIL_HOST_USER=you@gmail.com`
  and `EMAIL_HOST_PASSWORD=<a 16-character Gmail App Password>` (Google Account → Security →
  2-Step Verification → App passwords).
- **Admin alert email**: sign in wrongly 5 times as a demo user. The account locks, a HIGH alert
  is raised, and the admin email (`--admin-email`) receives it.
- **2FA**: Settings → Security → Turn on, then scan the QR code with an authenticator app.
- **Social sign-in** needs public callback URLs; set it up after deploying (DEPLOYMENT.md, A4).
  Google also accepts `http://localhost:5173/api/auth/social/google/callback/` for local testing
  (the Vite dev server forwards it to Django).

## 11. New API endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/verify-email/` · `/resend-verification/` | Email verification |
| POST | `/api/auth/password-reset/` · `/password-reset/confirm/` | Reset by email |
| POST | `/api/auth/mfa/verify/` | Second sign-in step |
| GET/POST | `/api/auth/mfa/setup/` · `/mfa/enable/` · `/mfa/disable/` | 2FA management |
| GET/POST/DELETE | `/api/auth/sessions/` · `/sessions/<id>/` | Devices and sign-out |
| GET/PATCH | `/api/auth/preferences/` | Email alert preference |
| GET | `/api/auth/social/providers/` · `/social/<p>/start/` · `/social/<p>/callback/` | Social sign-in |
| POST | `/api/users/<id>/revoke-sessions/` · `/reset-mfa/` | Admin actions |
| GET | `/api/security/risk/me/` · `/security/risk/` | Risk scores |
| GET | `/api/security/report/?days=30&format=pdf` | PDF/CSV report |
| GET/POST | `/api/personas/models/<id>/comparison/` | Supervised comparison |
| GET | `/api/notifications/emails/` | Email log (admin) |
| POST | `/api/assistant/chat/` | Chatbot |

The full interactive reference is at `/api/docs/`.

## 12. Expected viva questions

**Why not store the encryption key in the database?** Then anyone with a database dump could
decrypt every file. With envelope encryption, an attacker needs the master key (an environment
secret), the wrapped key (database) **and** the ciphertext (disk).

**Why GCM?** It is authenticated encryption: it gives confidentiality and tamper detection in one
step. CBC would need a separate MAC and has a history of padding-oracle attacks.

**What stops someone replaying a 2FA code they watched you type?** Each code is valid for one
30-second step, and the last used step is stored, so a code works once.

**Can an attacker take over an account through "Sign in with Facebook"?** Only if Facebook says the
email is verified. Unverified provider emails are refused, the `state` check blocks CSRF, and PKCE
stops a stolen authorization code being used.

**What if the mail server is down?** The request still succeeds. The email is marked FAILED in the
email log with the error, and the alert is still in the app.

**Why a rule-based risk score instead of ML?** It must be explainable to an administrator who acts
on it and to an auditor. Every point traces to a recorded fact. The ML component of the project is
the persona model; the per-user behavioural anomaly score already adds statistics on top.

**Why is the chatbot offline?** Sending users' security data to an external AI service would itself
be a data leak, which contradicts the project's purpose.
