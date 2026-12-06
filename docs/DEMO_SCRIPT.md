# Presentation Demo Script (about 12 minutes)

## Before the viva

1. Start MySQL, then run `python manage.py runserver` and `npm run dev`.
2. Run `python manage.py seed_demo --password "<demo password>"`. Add `--reset` if you've run it
   before.
3. Open `http://localhost:5173`.
4. Keep a small **real** PDF ready, plus a copy of any `.exe` renamed to `invoice.pdf`, for the
   upload demo.
5. Have `docs/figures/` open for the architecture, ER and ML slides.

## 1. Landing and sign-in (1 min)

- Show the landing page, then **User Login**.
- Sign in as `ayesha`. Point out that the password is never stored or logged. Explain that the
  access token lives in memory and the refresh token is in an HttpOnly cookie JavaScript can't read.

## 2. User dashboard and prediction (3 min)

- Walk through the dashboard: personal stat cards, charts and recent activity.
- Go to **My Prediction**. Enter age 38, income 75000, spending score 82, activity 20. The result
  is a **High Spender (Younger)** persona.
- Explain **assignment certainty**: how much closer the customer is to this persona's centre than to
  the next one. It is not a probability.
- More inputs, each checked against the shipped model:

  | Age | Income | Spending score | Activity | Persona | Certainty |
  |---|---|---|---|---|---|
  | 38 | 75000 | 82 | 20 | High Spender (Younger) | 0.93 |
  | 60 | 70000 | 76 | 19 | High Spender (Older) | 0.92 |
  | 42 | 51000 | 53 | 14 | Moderate Spender | 0.97 |
  | 35 | 28000 | 18 | 5 | Low Spender (Younger) | 0.93 |

- Show **Prediction History**, then **Export CSV**. Mention that exports are audited and rate-watched.

## 3. Protected files (2 min)

- Go to **My Files** and upload the real PDF as *Confidential*.
- Upload the renamed `.exe`. It is rejected ("content is a Windows executable"), and a security
  alert is raised.
- Point out the other users' files: Ayesha sees internal and public files, but **not** Hamza's
  highly confidential payroll.

## 4. Attack scenarios, as admin (4 min)

Log out and use **Admin Login** as `demo_admin`.

- **Dashboard:** system-wide cards, the unresolved-alerts bar, and security events by type.
- **Alerts:** these came from the real detection engine during seeding.
  - *Repeated failed sign-ins* for `sana`: her account is locked. Open **Users** and **Unlock** her.
  - *Unauthorised access* (**Critical**): `bilal` tried to download the highly confidential payroll
    file. The request was blocked.
  - *Excessive downloads* by `hamza`, and the *suspicious upload*.
  - *Bulk export*: already **Resolved**, with a note. Open it to show the audit trail.
- Acknowledge one alert, then resolve it with a note. The linked security event closes.
- **Security Events:** the hit count shows how the cooldown folds repeats into one event.
- **Detection Rules:** change *Repeated failed sign-ins* to threshold 3. Explain that the change
  applies immediately and is audited.
- **Activity Logs:** filter severity High. The log is append-only and can't be edited, even by
  admins.

## 5. Live attack (1 min)

- In a private window, try `ayesha` with a wrong password three times. At the new threshold the
  account locks.
- Back in the admin window, a new alert appears and the bell count goes up.

## 6. Model management (1 min)

- **Persona Models:** version, k = 5, silhouette, Davies–Bouldin, and the five personas.
- Rename a persona. Explain that the name is stored in the database and the model is untouched.
- Show the elbow and silhouette plots (`docs/figures/`), and explain why k = 5 (ML_MODEL_REPORT.md
  §2).

## If something goes wrong

- **"Can't reach the API server":** Django isn't running.
- **"No active model":** run `python manage.py register_persona_model`.
- **Locked out as admin:** `python manage.py shell -c "from accounts.models import User; User.objects.filter(username='demo_admin').update(locked_until=None)"`

## Version 2 additions (about 5 minutes)

1. **Sign-up with email verification.** Register a new account → "Check your email" → open the
   email (live inbox, or the server console locally) → click the link → sign in.
2. **Alert email to the admin.** In another window, enter a wrong password 5 times for a demo user
   → the account locks → show the admin's inbox: "[HIGH] Repeated failed sign-ins". Then show
   **Risk & Reports → Email log** with the SENT status.
3. **2FA.** Settings → Security → turn on, scan the QR code with a phone, sign out and back in with
   the 6-digit code. Show **Active sessions** and sign out another device.
4. **Social sign-in.** "Continue with Google" on the login page (deployed site).
5. **Encryption + ABAC.** As the Finance user (hamza), upload an Internal file with department
   *Finance*. Sign in as a Sales user (ayesha): the file isn't in her list, because lists apply the
   same attribute policy as downloads. As admin, change ayesha's department to Finance in
   **Users → Access**: now she sees it. Point out the *Encrypted* badge.
6. **Risk & Reports.** Open the highest-risk user's breakdown, then download the PDF report.
7. **Persona models.** Show the comparison chart (Random Forest 95%) and the feature importances.
8. **Chatbot.** Ask "what is my risk score?", then as admin "security summary", then
   "predict age 38 income 75000 spending 82 activity 20".

## Version 3 additions (about 5 minutes)

1. **Two companies, isolated.** Sign in as `globex_admin`: Users shows only Globex people, and Files
   and Alerts show none of Demo Corp's data. Sign in as the superuser and open **Platform**: both
   companies, member counts, plans; suspend Globex and show that `zara` can no longer sign in.
2. **Send a file.** As ayesha, share *customer-survey.csv* with sana (7-day expiry, 3 downloads). As
   sana, open **Shared with me** and download it. Back as ayesha, **Shared by me** shows it was opened.
3. **Blocked leak.** As ayesha, try to share *q3-sales-report.pdf* (Confidential, Sales) with bilal
   (Marketing): refused. As `demo_admin`, show the HIGH alert *Blocked attempt to share data* and the email.
4. **Protected persona.** As sana, open **My Persona**, type the cluster number and password.
5. **Recommendations file.** Predict a persona, **Download recommendations (.txt)**, then **Save to my
   files** and share it.
6. **Company admin.** As `demo_admin`, open **Organization**: change the brand colour and upload a
   logo (the sidebar updates), copy the invite link, send an email invitation, and turn on
   *Require two-factor authentication*.
7. **Model comparison.** **Persona models**: Logistic Regression 99% vs Linear Regression 41%, and why.
