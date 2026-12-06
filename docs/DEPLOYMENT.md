# Deployment

Three ways to run the system in production. All of them serve the React app and the API from **one
origin** (one domain), which the SameSite refresh cookie needs and which removes CORS entirely.

| Option | Cost | Best for | Persistent uploads |
|---|---|---|---|
| **A. Render + Aiven + Brevo** | free | a public URL on your own domain for the viva and your CV | no (see limits) |
| **B. Docker Compose** | free on your PC; a VPS costs a few dollars/month | a full demo with nothing lost | yes |
| **C. Ubuntu VPS (Nginx + systemd)** | a few dollars/month | the "industrial" reference setup | yes |

## 0. Before any deployment (once, on your own computer)

The repository ships without migration files. Generate them once, test locally, and commit them so
every server builds the same schema:

```bash
cd backend
python manage.py makemigrations
python manage.py migrate && python manage.py test        # or: pytest
git add */migrations/0*.py && git commit -m "Add initial migrations"
```

Generate the secrets you will paste into the hosting dashboard (keep a private copy of each; if
you lose `FILE_ENCRYPTION_KEY`, stored files can no longer be decrypted):

```bash
python -c "import secrets;print(secrets.token_urlsafe(50))"                     # SECRET_KEY
python -c "import secrets;print(secrets.token_urlsafe(50))"                     # JWT_SIGNING_KEY
python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"    # FILE_ENCRYPTION_KEY
```

Push the project to a GitHub repository (private is fine).

---

## A. Free cloud deployment with your own domain

```text
 browser ──HTTPS──► your-domain ──DNS──► Render (Docker: Gunicorn + Django + built React app)
                                              │  TLS                       │ HTTPS API
                                              ▼                            ▼
                                        Aiven MySQL (free)           Brevo (email, free)
```

### A1. Database: Aiven free MySQL

1. Sign up at aiven.io (no card needed) → **Create service** → **MySQL** → **Free plan**. Pick a
   region close to the Render region you will use (for example Europe → Frankfurt).
2. When it shows **Running**, open **Overview → Connection information**:
   - copy the **Service URI** (`mysql://avnadmin:…@….aivencloud.com:12345/defaultdb?ssl-mode=REQUIRED`);
     this is `DATABASE_URL`. The `?ssl-mode=REQUIRED` part is fine: the settings translate it;
   - download **CA certificate** (`ca.pem`). Its text is `DB_SSL_CA_PEM`, so the connection is
     encrypted *and* the server's identity is verified.
3. Free Aiven services power off after a long period without use. If the site says the database is
   unavailable, power the service on again from the Aiven console.

### A2. Email: Brevo (free, 300 emails/day)

Render's free tier blocks SMTP ports 25, 465 and 587, so the app sends mail over Brevo's HTTPS API
(`EMAIL_PROVIDER=brevo`) instead of Gmail SMTP.

1. Sign up at brevo.com → **Senders, domains & dedicated IPs → Senders → Add a sender** with the
   address mail should come from (your Gmail is fine) and confirm the code Brevo emails you.
2. **SMTP & API → API keys → Generate a new API key** → copy it: this is `BREVO_API_KEY`.
3. `DEFAULT_FROM_EMAIL` must be that verified sender, e.g. `Secure Persona <you@gmail.com>`.
4. Optional, better deliverability: once your domain works (A5), authenticate it in Brevo
   (**Senders & domains → Domains**: it gives you DKIM and DMARC records to add to your DNS).

What gets emailed: the sign-up verification link, password-reset links, security notices to users
(account locked, password changed, sign-in from a new place) and **every new HIGH or CRITICAL alert
to all active administrators** (plus `ALERT_EMAIL_EXTRA_RECIPIENTS`), capped at 30 per hour.
Admins can see every message and its delivery status in **Risk & Reports → Email log**.

### A3. The web service: Render

1. Sign up at render.com with GitHub → **New → Blueprint** → choose your repository. Render reads
   `render.yaml`, which builds the `Dockerfile` (React build + Django + Gunicorn) on the free plan.
2. Fill in the values it asks for:

   | Variable | Value |
   |---|---|
   | `ALLOWED_HOSTS` | `your-domain.com,www.your-domain.com` (the `.onrender.com` name is added automatically) |
   | `FRONTEND_URL` | `https://your-domain.com`; until the domain works, use `https://secure-persona.onrender.com` |
   | `FILE_ENCRYPTION_KEY` | from step 0 |
   | `DATABASE_URL` / `DB_SSL_CA_PEM` | from A1 (paste the whole `ca.pem` text, including the BEGIN/END lines) |
   | `BREVO_API_KEY` / `DEFAULT_FROM_EMAIL` | from A2 |
   | `ADMIN_USERNAME` / `ADMIN_EMAIL` / `ADMIN_PASSWORD` | the **platform operator** (created on the first start; never overwritten). Companies then register themselves at `/register-company`, or you create them |
   | `GOOGLE_…`, `FACEBOOK_…`, `GITHUB_…` | from A4, or leave empty: a provider without keys shows no button |
   | `SEED_DEMO` / `DEMO_PASSWORD` | `True` + a password to load the demo users, files and alerts for the viva |

   `SECRET_KEY` and `JWT_SIGNING_KEY` are generated by Render automatically.
3. **Apply**. The first build takes several minutes. On every start the container runs `migrate`,
   `collectstatic`, registers the shipped K-Means model, creates the admin, then starts Gunicorn.
4. Check `https://<name>.onrender.com/api/health/` → `"database": "up"`, then sign in.

### A4. Google, Facebook and GitHub sign-in

Each provider needs the **exact** callback URL. With your domain it is:

```text
https://your-domain.com/api/auth/social/google/callback/
https://your-domain.com/api/auth/social/facebook/callback/
https://your-domain.com/api/auth/social/github/callback/
```

(While testing on Render's address, use `https://<name>.onrender.com/...` and add the domain later.)

- **Google**: console.cloud.google.com → new project → **Google Auth Platform**. Under
  **Branding**, set the app name and support email, and add your domain to *Authorized domains*.
  **Audience**: External. **Clients → Create client → Web application**: add the callback above as
  an *Authorized redirect URI*. Copy the client ID and secret into `GOOGLE_CLIENT_ID` and
  `GOOGLE_CLIENT_SECRET`. While the app is in *Testing*, only the test users you list can sign in;
  publish it so anyone can (the basic email/profile scopes need no verification review).
- **Facebook**: developers.facebook.com → **Create app** → use case *Authenticate and request data
  from users with Facebook Login* → **Facebook Login → Settings**: add the callback to *Valid OAuth
  Redirect URIs*. Make sure the `email` permission is enabled. **App settings → Basic** gives the
  App ID and secret (`FACEBOOK_CLIENT_ID`, `FACEBOOK_CLIENT_SECRET`). It also needs a privacy policy
  URL (your home page works for a demo). Switch the app to **Live** for non-tester accounts.
- **GitHub**: github.com → Settings → Developer settings → **OAuth Apps → New OAuth App**:
  set the homepage to `https://your-domain.com` and the callback URL to the GitHub callback above.

Security rules the code enforces: a social sign-in links to an existing account **only when the
provider confirms the email is verified**. A new social user gets a normal USER account with an
already-verified email. If the account has 2FA, the code is still required after Google/Facebook.

### A5. Connect your free domain

1. In Render: your service → **Settings → Custom Domains → Add** `your-domain.com` (Render adds
   `www.your-domain.com` too and redirects one to the other).
2. At the company where you got the domain, open its **DNS** settings and add:

   | Type | Name / Host | Value |
   |---|---|---|
   | `CNAME` | `www` | `<name>.onrender.com` |
   | `A` (or `ALIAS`/`ANAME` if offered) | `@` | `216.24.57.1` (for ALIAS/ANAME: `<name>.onrender.com`) |

   Delete any existing `AAAA` records and any "parking"/forwarding records for the same names.
   If your free domain only allows a subdomain (for example `spp.your-name.dev`), add just a
   `CNAME` from that name to `<name>.onrender.com`. If you use Cloudflare DNS, use `CNAME`
   records and set them to **DNS only** (grey cloud) until Render shows the certificate.
3. Back in Render, click **Verify**. The HTTPS certificate is issued automatically (minutes, up to
   a few hours while DNS spreads).
4. Update `FRONTEND_URL=https://your-domain.com` and `ALLOWED_HOSTS` in Render → **Environment**
   (this redeploys), and add the domain's callback URLs to Google/Facebook/GitHub.

### A5b. Running it for several companies

- The `ADMIN_*` account is the **platform operator**: it sees every company under **Platform** and can
  suspend a company, change its plan or seat limit, and manage the shared persona model.
- Companies sign up at `https://your-domain.com/register-company` (`ALLOW_ORGANIZATION_SIGNUP=False`
  restricts this to you). Their admins invite staff by link, code, email or company domain.
- Run `python manage.py apply_retention` daily to apply each company's log-retention period
  (a Render cron job, a VPS cron or the systemd timer).

### A6. Free-tier limits (say these in the viva: they are hosting limits, not design flaws)

- **Cold start**: the service sleeps after 15 minutes without visitors; the next visit takes about
  a minute. Open the site a few minutes before presenting. A free uptime monitor (e.g. UptimeRobot)
  pinging `/healthz` every 10 minutes keeps it awake (750 free hours/month covers one service).
- **No persistent disk**: uploaded protected files are lost when the service restarts or
  redeploys (database rows remain; opening a lost file reports it as missing and quarantines it for review). For
  permanent storage, use option B/C, or a paid Render disk mounted at `/app/data`.
- **No hourly job**: the hourly behaviour analysis (`run_behavior_analysis`) needs a cron service.
  Real-time detection (rules, alerts, emails) still runs on every request; on a VPS the systemd
  timer in `deploy/` runs the hourly job.
- **Aiven free** is a single small node (about 1 GB of storage) that may power off when unused.

---

## B. Docker Compose (your PC or any VPS)

Needs Docker Desktop (Windows/macOS) or Docker Engine (Linux).

```bash
cp deploy/docker.env.example deploy/docker.env     # fill in the keys (see step 0)
printf "DB_PASSWORD=%s\nDB_ROOT_PASSWORD=%s\n" "$(openssl rand -hex 16)" "$(openssl rand -hex 16)" > .env
docker compose up -d --build
docker compose logs -f app                         # wait for "Listening at: http://0.0.0.0:8000"
```

Open http://localhost:8000. MySQL data and uploaded files are kept in Docker volumes. On a VPS,
put Caddy or Nginx in front for HTTPS, then set `SECURE_SSL_REDIRECT=True`, `TRUSTED_PROXY_COUNT=1`,
and `FRONTEND_URL=https://your-domain.com`, and point your domain's `A` record at the server's IP.

---

## C. Ubuntu VPS with Nginx and systemd

The production layout serves everything from **one origin**. Nginx serves the built React app and
proxies `/api` to Gunicorn on `127.0.0.1:8000`. One origin is required for the SameSite=Strict
refresh cookie, and it removes the need for CORS in production.

```text
/srv/secure-persona/
├── backend/            (.venv, .env, staticfiles/)
├── frontend/dist/      (built SPA)
├── deploy/
└── private_storage/    (PROTECTED_FILES_ROOT, owned by the service user, not web-served)
```

### C1. System packages and user

```bash
sudo apt install python3.12-venv python3-dev default-libmysqlclient-dev build-essential pkg-config \
                 mysql-server nginx nodejs npm certbot python3-certbot-nginx
sudo useradd --system --create-home --home-dir /srv/secure-persona secure-persona
```

Create the database and user as in the README (step 1), with a strong password.

### C2. Backend

```bash
cd /srv/secure-persona/backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && chmod 600 .env
```

Edit `.env`:

- `DEBUG=False`
- `SECRET_KEY` and `JWT_SIGNING_KEY` (new random values)
- `ALLOWED_HOSTS=example.com`
- `FRONTEND_URL=https://example.com`
- `TRUSTED_PROXY_COUNT=1`
- `PROTECTED_FILES_ROOT=/srv/secure-persona/private_storage`
- the `DB_*` values

Then:

```bash
export DJANGO_SETTINGS_MODULE=config.settings.prod
.venv/bin/python manage.py migrate
.venv/bin/python manage.py register_persona_model
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py check --deploy          # Django's production checklist
```

### C3. Frontend

```bash
cd /srv/secure-persona/frontend
npm ci && npm run build           # output: dist/
```

### C4. Services

```bash
sudo cp /srv/secure-persona/deploy/secure-persona.service /etc/systemd/system/
sudo cp /srv/secure-persona/deploy/behavior-analysis.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now secure-persona behavior-analysis.timer
```

### C5. Nginx and TLS

```bash
sudo cp /srv/secure-persona/deploy/nginx.conf /etc/nginx/sites-available/secure-persona   # edit server_name
sudo ln -s /etc/nginx/sites-available/secure-persona /etc/nginx/sites-enabled/
sudo certbot certonly --nginx -d example.com
sudo nginx -t && sudo systemctl reload nginx
```

### C6. After deploying

- `https://example.com/api/health/` should return `"database": "up"`.
- Sign in as the superuser. Confirm that Security → Detection rules lists 10 rules and that Persona
  models shows an active version.
- Back up MySQL and `private_storage/` together: file rows and file bytes must stay consistent.
- Run `pip-audit` and `npm audit` periodically.
- The Django admin site is off in production. Set `ENABLE_DJANGO_ADMIN=True` only temporarily if it
  is needed.

## Windows (local presentation machine)

Use the development instructions in the README. For the hourly behaviour analysis, create a Task
Scheduler task that runs `<path>\backend\.venv\Scripts\python.exe manage.py run_behavior_analysis`
with "Start in" set to the backend folder.
