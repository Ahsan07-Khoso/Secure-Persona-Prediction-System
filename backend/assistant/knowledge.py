"""
The assistant's knowledge base: answers about how the system works. Each entry has example
phrasings (used to train the intent classifier), an answer and optional in-app links.
Answers use a small markdown subset the chat widget renders: **bold**, "- " bullets, [text](/route).
"""

FAQ: dict[str, dict] = {
    # ------------------------------------------------------------------ companies, sharing, protected persona
    "faq_share_file": {
        "examples": ["how do i share a file", "send a file to a colleague", "how to send file to another user",
                     "share document with my team", "how does file sharing work", "can i send files to others"],
        "answer": "Open **My Files** and use the **share** button next to a file. Pick colleagues, add a message, and "
                  "optionally an expiry date or download limit. The data protection policy checks every recipient: "
                  "if someone's clearance or department doesn't allow the file, **nothing is shared** and the attempt "
                  "is recorded as a security event. You can withdraw access any time from **Shared files**.",
        "links": [("My files", "/files"), ("Shared files", "/shared")],
    },
    "faq_shared_with_me": {
        "examples": ["where are files shared with me", "received files", "who sent me a file", "open a shared file",
                     "inbox of shared files"],
        "answer": "Files colleagues sent you are under **Shared files → Shared with me**. You also get an email when "
                  "someone shares a file with you. Downloads are checked against the policy each time and recorded.",
        "links": [("Shared files", "/shared")],
    },
    "faq_persona_view": {
        "examples": ["why do i need my password to see my persona", "how do i view my persona", "unlock persona",
                     "cluster number and password", "protected persona view"],
        "answer": "Personas are protected data. On **My Persona**, enter the **cluster number** from your prediction "
                  "and **re-enter your password** (step-up authentication). Wrong passwords count towards the account "
                  "lockout, and every view is recorded in your activity log.",
        "links": [("My persona", "/persona")],
    },
    "faq_recommendation_file": {
        "examples": ["download recommendations", "recommendations text file", "save recommendations as file",
                     "export my recommendations", "recommendation txt"],
        "answer": "After a prediction, use **Download recommendations (.txt)**, or **Save to my files** to store it as "
                  "an encrypted protected file you can then share with colleagues. Downloads are recorded as data exports.",
        "links": [("Prediction history", "/predictions")],
    },
    "faq_join_company": {
        "examples": ["how do i join my company", "invite code", "how to register my company", "create organisation",
                     "what is an organization", "multiple companies", "can other companies see our data"],
        "answer": "Each company has its own **isolated workspace**: its admins see only their own people, files, "
                  "alerts and logs, never another company's. Join with your company's **invite link or code**, a "
                  "personal email invitation, or your work email if your company enabled it. To start a new workspace, "
                  "use **Register your company** on the home page.",
        "links": [("Register your company", "/register-company")],
    },
    # ------------------------------------------------------------------ personas & ML
    "faq_persona": {
        "examples": ["what is a persona", "what does persona mean", "explain customer personas", "what are the personas",
                     "which personas exist", "list of personas"],
        "answer": "A **persona** is a group of customers with similar age, income, spending and purchase activity. "
                  "The system found **5 personas** in 2,023 real customers:\n- Low Spender (Younger)\n- Low Spender (Older)\n"
                  "- Moderate Spender\n- High Spender (Younger)\n- High Spender (Older)",
        "links": [("Predict a persona", "/predict")],
    },
    "faq_how_prediction": {
        "examples": ["how does prediction work", "how is my persona predicted", "how does the model predict",
                     "explain the prediction process", "what happens when i predict"],
        "answer": "Your inputs are checked, scaled with the same **StandardScaler** used in training, and the system "
                  "picks the **nearest persona centre** found by K-Means. It also shows an *assignment certainty* "
                  "(1 − d1/d2): close to 1 means clearly inside one persona, near 0 means on a boundary. "
                  "It is not a probability.",
        "links": [("Try a prediction", "/predict")],
    },
    "faq_certainty": {
        "examples": ["what is certainty", "what does confidence mean", "what is assignment certainty",
                     "is confidence a probability", "why is my certainty low"],
        "answer": "**Assignment certainty = 1 − d1 / d2**, where d1 and d2 are the distances to the nearest and "
                  "second-nearest persona centres. 1.0 = right at the centre; near 0 = between two personas. "
                  "K-Means doesn't produce probabilities, so this is a geometric certainty, not a probability.",
    },
    "faq_kmeans": {
        "examples": ["what algorithm is used", "why kmeans", "which machine learning model", "why unsupervised learning",
                     "why not random forest", "why clustering"],
        "answer": "Personas are found with **K-Means clustering** (unsupervised) because the dataset has no persona "
                  "labels to learn from. A **Decision Tree** and **Random Forest** are then trained on the K-Means "
                  "personas for comparison: the Random Forest reproduces them with about **95% accuracy** on unseen "
                  "customers, which shows the personas are well defined.",
        "links": [("Model comparison", "/admin/models")],
        "admin_links": True,
    },
    "faq_why_k5": {
        "examples": ["why 5 personas", "why k 5", "how was k chosen", "why five clusters", "elbow method silhouette",
                     "why not 2 or 3 clusters"],
        "answer": "k was chosen with the **Elbow method**: the curve bends at **k = 5**. The silhouette score is "
                  "highest at k = 2, but that only splits low vs high spenders. k = 5 also beats k = 4 and k = 6 on "
                  "silhouette (0.326) and Davies–Bouldin (1.024), and it was identical across 4 random seeds "
                  "(Adjusted Rand Index 1.0).",
    },
    "faq_features_dataset": {
        "examples": ["what data is used", "which dataset", "what features are used", "where does the data come from",
                     "how many customers in the dataset", "how was the data cleaned"],
        "answer": "The model uses the Kaggle **Customer Personality Analysis** dataset: 2,240 customers, of which "
                  "**2,023** remain after cleaning (duplicates, missing income, impossible ages and an outlier removed). "
                  "Features: **age, income, spending score (1–100)** and **activity frequency** (number of purchases).",
    },
    # ------------------------------------------------------------------ security concepts
    "faq_dlp": {
        "examples": ["what is data leakage prevention", "what is dlp", "how does the system prevent leaks",
                     "how is data protected", "what security features are there"],
        "answer": "Data leakage prevention (DLP) watches risky actions and stops them. Every action is logged, and "
                  "**10 detection rules** check for things like repeated failed sign-ins, opening someone else's "
                  "confidential file, too many downloads, bulk exports, disguised uploads or a stolen session token. "
                  "Depending on the rule the system **logs, alerts, blocks, locks the account or signs out every "
                  "session**, and administrators get an email for serious alerts.",
        "links": [("Alerts", "/alerts")],
    },
    "faq_rules": {
        "examples": ["what detection rules exist", "list the security rules", "what triggers an alert",
                     "when is an alert raised", "can rules be changed"],
        "answer": "The 10 rules: repeated failed sign-ins (locks the account), unauthorised request bursts, "
                  "refresh-token reuse (signs out everywhere), bulk export, confidential and highly confidential "
                  "access denied (blocked), sensitive file access (audited), excessive downloads, suspicious upload "
                  "and abnormal activity (z-score ≥ 3 against your own 14-day baseline). Admins can tune thresholds.",
        "links": [("Detection rules", "/admin/rules")],
        "admin_links": True,
    },
    "faq_encryption": {
        "examples": ["are my files encrypted", "how are files stored", "what encryption is used", "is data encrypted at rest",
                     "aes 256 gcm", "envelope encryption"],
        "answer": "Yes. Every uploaded file is encrypted with **AES-256-GCM** before it touches the disk, using its "
                  "**own random key**. That key is itself encrypted with a master key kept outside the database "
                  "(envelope encryption). On download the file is decrypted, its authentication tag and SHA-256 "
                  "checksum are verified, and a tampered file is quarantined instead of served.",
        "links": [("My files", "/files")],
    },
    "faq_sensitivity": {
        "examples": ["what are sensitivity levels", "difference between confidential and internal", "who can see my file",
                     "what does highly confidential mean", "file classification levels", "who can open confidential files"],
        "answer": "- **Public**: any signed-in user\n- **Internal**: users with Internal clearance (and the same "
                  "department, if the file has one)\n- **Confidential**: you and admins, plus colleagues in the file's "
                  "department who have Confidential clearance\n- **Highly confidential**: only you and admins; every "
                  "access is audited and only admins can delete it",
        "links": [("My files", "/files")],
    },
    "faq_abac": {
        "examples": ["what is department", "what is clearance", "what is attribute based access control", "what is abac",
                     "how do departments work", "share a file with my department"],
        "answer": "Access uses **roles plus attributes** (ABAC). You have a **department** and a **clearance** level; "
                  "files have a **sensitivity** and an optional **department**. To share a confidential file with "
                  "your team, set its department: colleagues in that department with Confidential clearance can open "
                  "it, nobody else can. An administrator assigns departments and clearance.",
    },
    "faq_access_denied": {
        "examples": ["why was my access denied", "i cant open a file", "file access blocked", "why cant i download",
                     "permission denied on file", "downloads paused", "what does quarantined mean",
                     "why is my file quarantined"],
        "answer": "Access to a file is refused when its sensitivity, department or your clearance doesn't allow it. "
                  "Each refused attempt is recorded and may raise an alert. If downloads are **paused**, you "
                  "downloaded unusually many files in a few minutes; an administrator has been notified. A "
                  "**quarantined** file failed its integrity check and can't be downloaded until an admin reviews it.",
    },
    "faq_lockout": {
        "examples": ["my account is locked", "why was i locked out", "how to unlock my account", "too many failed logins",
                     "account temporarily locked", "what happens if i enter the wrong password many times"],
        "answer": "After **5 failed sign-ins within 15 minutes** the account is locked for 15 minutes and you get an "
                  "email. Wait and try again, use **Forgot password** (a reset also lifts the lock), or ask an "
                  "administrator to unlock it.",
        "links": [("Forgot password", "/forgot-password")],
    },
    # ------------------------------------------------------------------ account help
    "faq_reset_password": {
        "examples": ["i forgot my password", "reset password", "how to change my password", "cant remember password",
                     "change password"],
        "answer": "- Forgot it: use **Forgot password** on the sign-in page; we email a single-use link valid for 60 minutes.\n"
                  "- Know it: go to **Settings → Security → Change password**. Changing it signs out your other devices.",
        "links": [("Forgot password", "/forgot-password"), ("Settings", "/settings")],
    },
    "faq_verify_email": {
        "examples": ["i did not get the verification email", "how to verify my email", "verification link expired",
                     "email not verified", "resend verification email", "confirm my email"],
        "answer": "After signing up we email a verification link (valid 24 hours). Check spam/promotions folders. "
                  "If it expired or never arrived, use **Resend verification email** on the sign-in page.",
        "links": [("Sign in", "/login")],
    },
    "faq_2fa": {
        "examples": ["how do i enable two factor authentication", "turn on 2fa", "set up authenticator app",
                     "what is two factor", "protect my account with 2fa"],
        "answer": "Go to **Settings → Security → Two-factor authentication**, scan the QR code with Google "
                  "Authenticator, Microsoft Authenticator or Authy, and enter the 6-digit code. Save the **recovery "
                  "codes**: each works once if you lose your phone.",
        "links": [("Set up 2FA", "/settings")],
    },
    "faq_2fa_lost": {
        "examples": ["i lost my phone", "lost authenticator", "2fa code not working", "cant get my 2fa code",
                     "use recovery code"],
        "answer": "On the code screen, enter one of your **recovery codes** instead of the 6-digit code (each works "
                  "once). If you have none left, an administrator can turn off two-factor authentication for your "
                  "account. If codes are always rejected, check your phone's time is set automatically.",
    },
    "faq_social": {
        "examples": ["sign in with google", "login with facebook", "can i use github to login", "social login",
                     "continue with google"],
        "answer": "Yes. Use **Continue with Google / Facebook / GitHub** on the sign-in page (shown when the "
                  "administrator has enabled them). Your provider's verified email is used to find or create your "
                  "account; no password is shared with us. You can still set a password later with **Forgot password**.",
        "links": [("Sign in", "/login")],
    },
    "faq_sessions_help": {
        "examples": ["how to sign out other devices", "log out everywhere", "someone else is logged in",
                     "remove a device", "manage sessions"],
        "answer": "Open **Settings → Security → Active sessions**. You can sign out any single device or every other "
                  "device at once; signed-out devices lose access immediately.",
        "links": [("Active sessions", "/settings")],
    },
    "faq_alert_workflow": {
        "examples": ["how do alerts work", "how to resolve an alert", "acknowledge alert", "what does alert status mean",
                     "alert new acknowledged resolved"],
        "answer": "Alerts move **New → Acknowledged → Resolved**. Acknowledging says someone is investigating; "
                  "resolving needs a written note so the outcome is auditable, and closes the linked security event. "
                  "Administrators get an email for **High** and **Critical** alerts.",
        "links": [("Alerts", "/alerts")],
    },
    "faq_risk_score": {
        "examples": ["what is a risk score", "how is risk calculated", "why is my risk high", "risk bands",
                     "how to lower my risk"],
        "answer": "The **risk score (0–100)** adds up recent security events (recent ones weigh more), open alerts, a "
                  "locked account and failed sign-ins; two-factor authentication lowers it. Bands: Low (0–19), "
                  "Guarded (20–44), Elevated (45–69), High (70+). Every point is listed, so you can see what to fix.",
    },
    "faq_privacy": {
        "examples": ["what data do you log about me", "is my activity tracked", "privacy", "who can see my activity",
                     "do you store my password"],
        "answer": "Security-relevant actions are logged (sign-ins, predictions, file access, exports) with time, IP "
                  "address and endpoint — never your password or tokens. You see your own activity; administrators "
                  "see all of it. Passwords are stored only as salted PBKDF2 hashes.",
        "links": [("My activity", "/activity")],
    },
    "faq_report": {
        "examples": ["download security report", "generate report", "export security report pdf", "security summary report"],
        "answer": "Administrators can download a **PDF or CSV security report** (alerts, rules that fired, "
                  "highest-risk users, two-factor coverage) from the **Risk & Reports** page.",
        "links": [("Risk & Reports", "/admin/risk")],
        "admin_links": True,
    },
    "faq_tech_stack": {
        "examples": ["what technology is used", "tech stack", "how was this built", "which framework", "frontend backend database"],
        "answer": "**Frontend:** React + TypeScript (Vite, Tailwind). **Backend:** Django REST Framework with JWT. "
                  "**Database:** MySQL. **ML:** scikit-learn (K-Means, Random Forest, Decision Tree). Files are "
                  "encrypted with AES-256-GCM; email via SMTP or Brevo.",
    },
    "faq_project": {
        "examples": ["what is this project", "what does this system do", "about this application", "purpose of the system"],
        "answer": "This is the **Secure Persona Prediction and Data Leakage Prevention System**, a final year "
                  "project at MUET Jamshoro. It predicts customer personas with machine learning and protects the "
                  "underlying data with authentication, access control, monitoring, encryption and alerts.",
    },
}

SMALL_TALK = {
    "greet": {"examples": ["hi", "hello", "hey there", "good morning", "salam", "assalam o alaikum", "hello assistant"]},
    "thanks": {"examples": ["thanks", "thank you", "great thanks", "thanks a lot", "that helped", "shukriya"]},
    "bye": {"examples": ["bye", "goodbye", "see you later", "allah hafiz", "that's all for now"]},
    "who": {"examples": ["who are you", "what kind of bot are you", "are you a bot", "are you chatgpt", "what is your name"]},
    "help": {"examples": ["help", "what can you do", "how can you help", "what can i ask", "commands", "menu"]},
}

# Data intents: answered from the database for the signed-in user (assistant/data.py).
DATA_INTENTS = {
    "my_persona": ["what is my persona", "my latest prediction", "my last persona", "which persona am i",
                   "show my prediction result", "my prediction history"],
    "predict_inline": ["predict persona for age 38 income 75000 spending 82 activity 20",
                       "predict age 30 income 40000 spending score 50 purchases 10", "run a prediction for a customer",
                       "predict customer age income spending activity"],
    "my_alerts": ["do i have any alerts", "my open alerts", "show my alerts", "any security warnings for me",
                  "how many alerts do i have"],
    "my_files": ["how many files do i have", "my files", "list my files", "my uploaded documents", "how much storage"],
    "my_risk": ["what is my risk score", "am i at risk", "my risk level", "how risky is my account"],
    "my_sessions": ["where am i signed in", "my active sessions", "which devices are logged in", "show my devices"],
    "my_security": ["is my account secure", "is 2fa on for me", "my security status", "check my account security",
                    "is my email verified"],
    "admin_summary": ["security summary", "what happened today", "security overview today", "today's security status",
                      "give me a security summary"],
    "admin_open_alerts": ["open critical alerts", "show unresolved alerts", "high severity alerts", "which alerts need attention",
                          "list new alerts"],
    "admin_risky_users": ["highest risk users", "who is the riskiest user", "top risky users", "which users are suspicious"],
    "admin_locked_users": ["which accounts are locked", "locked users", "show locked accounts"],
    "admin_model": ["model accuracy", "which model is active", "model performance", "random forest accuracy",
                    "show model metrics", "silhouette score"],
    "admin_no_2fa": ["admins without 2fa", "who has not enabled two factor", "users without 2fa", "two factor coverage"],
}

ADMIN_INTENTS = {k for k in DATA_INTENTS if k.startswith("admin_")}

SUGGESTIONS_USER = ["What is my persona?", "Do I have any alerts?", "What is my risk score?", "How do I turn on 2FA?",
                    "Are my files encrypted?", "Predict age 38 income 75000 spending 82 activity 20"]
SUGGESTIONS_ADMIN = ["Security summary", "Open critical alerts", "Highest risk users", "Model accuracy",
                     "Admins without 2FA", "Which accounts are locked?"]
SUGGESTIONS_ANON = ["What is this project?", "What is a persona?", "How are files protected?", "Sign in with Google?",
                    "I forgot my password"]
