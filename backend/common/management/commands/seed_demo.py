"""
Populate a clearly marked demo dataset for the FYP presentation.

    python manage.py seed_demo --password "<a password for the demo accounts>"
    python manage.py seed_demo --password "..." --reset     # remove old demo data first

What it creates (all demo accounts use the @demo.local email domain):
  * two companies, to show tenant isolation: "Demo Corp" (demo_admin + 4 users) and "Globex Ltd"
    (globex_admin + zara). Neither company can see the other's people, files, alerts or logs;
  * 30 days of activity history, predictions made with the ACTIVE model, and protected files at
    every sensitivity level, plus files shared between colleagues;
  * security scenarios produced by the REAL detection engine (not hand-written alerts):
    failed sign-ins -> account lock, a blocked highly confidential access, a bulk export,
    excessive downloads, a disguised upload, and a file share blocked by the policy (a confidential
    Sales report sent to Marketing). One alert is resolved to show the workflow.

Passwords are never hard-coded: they come from --password or the DEMO_PASSWORD variable.
"""
from __future__ import annotations

import os
import random
from datetime import timedelta
from decimal import Decimal

import numpy as np
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import RequestFactory
from django.utils import timezone

from activity.models import ActivityLog
from activity.services import record_activity
from alerts.models import Alert
from alerts.services import resolve_alert
from common.choices import ActivityAction, FileSecurityStatus, Sensitivity
from data_protection import engine
from data_protection.models import SecurityEvent
from common import crypto
from common.keys import master_key
from files.models import FileShare, ProtectedFile
from organizations.models import Organization
from files.storage import save_stream
from files.validators import MIME_TYPES
from files.tests import samples
from personas.models import ModelVersion, PersonaLabel, PersonaProfile
from personas.services import get_active_model, register_model_version, activate_model_version
from predictions.models import Prediction

DOMAIN = "demo.local"
DEMO_ORGS = ["demo-corp", "globex"]
USERS = [  # username, first, last, age, gender, department, clearance
    ("ayesha", "Ayesha", "Khan", 29, "FEMALE", "Sales", "CONFIDENTIAL"),
    ("bilal", "Bilal", "Ahmed", 34, "MALE", "Marketing", "INTERNAL"),
    ("hamza", "Hamza", "Ali", 41, "MALE", "Finance", "CONFIDENTIAL"),
    ("sana", "Sana", "Memon", 26, "FEMALE", "Sales", "CONFIDENTIAL"),
]
# Attribute-based access demo: the Sales confidential report is shared with the Sales department, so
# sana (Sales, CONFIDENTIAL clearance) can open it but bilal (Marketing) can't.
FILES = [  # owner, name, bytes, sensitivity, description, department
    ("ayesha", "customer-survey.csv", samples.CSV, Sensitivity.INTERNAL, "Customer survey responses", ""),
    ("ayesha", "q3-sales-report.pdf", samples.PDF, Sensitivity.CONFIDENTIAL, "Quarterly sales figures", "Sales"),
    ("hamza", "staff-salaries.xlsx", samples.XLSX, Sensitivity.HIGHLY_CONFIDENTIAL, "Payroll", "Finance"),
    ("bilal", "product-brochure.pdf", samples.PDF + b"%brochure", Sensitivity.PUBLIC, "Public brochure", ""),
    ("sana", "meeting-notes.txt", b"Team meeting notes\n", Sensitivity.INTERNAL, "Weekly notes", "Sales"),
]


class Command(BaseCommand):
    help = "Create demo users, history, predictions, files and real security scenarios for the presentation."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=os.environ.get("DEMO_PASSWORD"))
        parser.add_argument("--admin-email", default="",
                            help="Real address for demo_admin, so you receive the security alert emails during the demo.")
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data first.")

    def handle(self, *args, **opts):
        password = opts["password"]
        if not password:
            raise CommandError("Provide --password (or set DEMO_PASSWORD). It is used for every demo account.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError("Demo password is too weak: " + " ".join(exc.messages)) from exc

        self.admin_email = (opts.get("admin_email") or "").strip().lower()
        User = get_user_model()
        if self._demo_users().exists():
            if not opts["reset"]:
                raise CommandError("Demo data already exists. Re-run with --reset to recreate it.")
            self._reset()

        if ModelVersion.get_active() is None:
            versions = sorted(p.name for p in settings.ML_SAVED_MODELS_DIR.glob("v*") if (p / "metadata.json").exists())
            if not versions:
                raise CommandError("No trained model found. Run `python manage.py train_persona_model` first.")
            activate_model_version(register_model_version(versions[-1]))

        random.seed(7)
        with transaction.atomic():
            admin, users = self._users(password)
            self._history(users)
            self._predictions(users)
            files = self._files(users)
        self._scenarios(admin, users, files)

        self.stdout.write(self.style.SUCCESS(
            f"Demo ready. Demo Corp admin: demo_admin (invite code {self.org.invite_code}); users: "
            f"{', '.join(u for u, *_ in USERS)}. Globex Ltd: globex_admin, zara "
            f"(emails @{DOMAIN}; password as given). 'sana' is locked by the failed sign-in scenario; "
            f"unlock her from Users to demonstrate the admin workflow."))

    # ------------------------------------------------------------------ steps
    @staticmethod
    def _demo_users():
        from django.db.models import Q

        return get_user_model().objects.filter(Q(email__endswith=f"@{DOMAIN}") |
                                               Q(username__in=["demo_admin", "globex_admin"]))

    def _reset(self):
        demo = self._demo_users()
        Alert.objects.filter(user__in=demo).delete()
        SecurityEvent.objects.filter(user__in=demo).delete()
        SecurityEvent.objects.filter(user__isnull=True, description__contains="demo-intruder").delete()
        FileShare.objects.filter(sender__in=demo).delete()
        PersonaProfile.objects.filter(user__in=demo).delete()
        Prediction.objects.filter(user__in=demo).delete()
        for f in ProtectedFile.all_objects.filter(owner__in=demo):
            (settings.PROTECTED_FILES_ROOT / f.storage_path).unlink(missing_ok=True)
        ProtectedFile.all_objects.filter(owner__in=demo).delete()
        ActivityLog.objects.filter(user__in=demo).delete()  # queryset delete: demo data only
        # Everything else that belongs to the demo companies (emails, rule overrides, logs written by
        # other accounts about them), so the organisations themselves can be removed.
        from data_protection.models import DetectionRule
        from notifications.models import EmailLog

        in_demo = {"organization__slug__in": DEMO_ORGS}
        for model in (FileShare, Alert, SecurityEvent, DetectionRule, EmailLog, Prediction):
            model.objects.filter(**in_demo).delete()
        ActivityLog.objects.filter(**in_demo).delete()
        for f in ProtectedFile.all_objects.filter(**in_demo):
            (settings.PROTECTED_FILES_ROOT / f.storage_path).unlink(missing_ok=True)
        ProtectedFile.all_objects.filter(**in_demo).delete()
        demo.delete()
        Organization.objects.filter(slug__in=DEMO_ORGS).delete()
        self.stdout.write("Removed previous demo data.")

    def _users(self, password):
        User = get_user_model()
        self.org = Organization.objects.create(name="Demo Corp", slug="demo-corp", plan="BUSINESS", max_users=100,
                                               primary_color="#2563EB", allowed_email_domains=[DOMAIN],
                                               allow_domain_signup=True)
        other = Organization.objects.create(name="Globex Ltd", slug="globex", plan="FREE", max_users=25,
                                            primary_color="#7C3AED")
        admin = User.objects.create_user("demo_admin", self.admin_email or f"admin@{DOMAIN}", password, first_name="Demo",
                                         last_name="Administrator", role="ADMIN", department="IT Security",
                                         clearance="CONFIDENTIAL", organization=self.org)
        users = {}
        for username, first, last, age, gender, department, clearance in USERS:
            users[username] = User.objects.create_user(username, f"{username}@{DOMAIN}", password, first_name=first,
                                                       last_name=last, age=age, gender=gender, department=department,
                                                       clearance=clearance, organization=self.org)
        # A second company, so the viva can show that companies can't see each other's data.
        User.objects.create_user("globex_admin", f"globex.admin@{DOMAIN}", password, first_name="Globex",
                                 last_name="Administrator", role="ADMIN", clearance="CONFIDENTIAL", organization=other)
        User.objects.create_user("zara", f"zara@{DOMAIN}", password, first_name="Zara", last_name="Shah", age=31,
                                 gender="FEMALE", department="Operations", organization=other)
        self.org.created_by = admin
        self.org.save(update_fields=["created_by"])
        return admin, users

    def _history(self, users):
        """30 days of ordinary sign-ins and file access, so charts and baselines have shape."""
        now = timezone.now()
        rows = []
        for user in users.values():
            for day in range(30, 0, -1):
                if random.random() < 0.75:
                    ts = now - timedelta(days=day, hours=random.randint(0, 9), minutes=random.randint(0, 59))
                    rows.append(ActivityLog(user=user, organization_id=user.organization_id, action=ActivityAction.LOGIN,
                                            description=f"{user.username} signed in",
                                            ip_address=f"192.168.1.{10 + user.pk % 200}", timestamp=ts))
                    if random.random() < 0.4:
                        rows.append(ActivityLog(user=user, organization_id=user.organization_id,
                                                action=ActivityAction.FILE_DOWNLOAD, description="Downloaded a file",
                                                ip_address=f"192.168.1.{10 + user.pk % 200}", timestamp=ts + timedelta(minutes=5)))
        ActivityLog.objects.bulk_create(rows)

    def _predictions(self, users):
        """Inputs are sampled around the real centroids of the active model, then predicted by it."""
        mv, predictor = get_active_model()
        mean = np.asarray(predictor.metadata["scaler"]["mean"])
        scale = np.asarray(predictor.metadata["scaler"]["scale"])
        centers = np.asarray(predictor.metadata["centroids_scaled"]) * scale + mean
        labels = {l.cluster_id: l for l in PersonaLabel.objects.filter(model_version=mv)}
        now = timezone.now()
        for user in users.values():
            last = None
            for i in range(random.randint(4, 7)):
                c = centers[random.randrange(len(centers))]
                age = int(np.clip(round(c[0] + random.gauss(0, 5)), 18, 100))
                income = float(np.clip(round(c[1] + random.gauss(0, 6000), -2), 1000, 10_000_000))
                score = float(np.clip(round(c[2] + random.gauss(0, 8), 1), 1, 100))
                activity = int(np.clip(round(c[3] + random.gauss(0, 3)), 0, 1000))
                out = predictor.predict({"age": age, "income": income, "spending_score": score, "activity_frequency": activity})
                last = Prediction.objects.create(
                    user=user, organization_id=user.organization_id, model_version=mv, persona_label=labels[out.cluster_id], age=age,
                    gender=user.gender, income=Decimal(str(income)), spending_score=Decimal(str(score)),
                    activity_frequency=activity, cluster_id=out.cluster_id, confidence=out.certainty,
                    distance_to_centroid=out.distance, created_at=now - timedelta(days=random.randint(0, 28), hours=random.randint(0, 20)),
                )
                ActivityLog.objects.bulk_create([ActivityLog(user=user, organization_id=user.organization_id,
                                                             action=ActivityAction.PREDICTION,
                                                             description=f"Predicted persona: {labels[out.cluster_id].label}",
                                                             timestamp=last.created_at)])
            PersonaProfile.objects.update_or_create(user=user, defaults={"current_prediction": last})

    def _files(self, users):
        created = {}
        for owner, name, data, level, description, department in FILES:
            ext = "." + name.rsplit(".", 1)[1]
            key = crypto.new_data_key()  # demo files are encrypted at rest, exactly like real uploads
            relative, secure, sha, size = save_stream(settings.PROTECTED_FILES_ROOT, [data], ext, data_key=key)
            created[name] = ProtectedFile.objects.create(
                owner=users[owner], organization_id=users[owner].organization_id, original_filename=name, secure_filename=secure, mime_type=MIME_TYPES[ext],
                extension=ext, size_bytes=size, sha256=sha, sensitivity=level, department=department,
                security_status=FileSecurityStatus.CLEAN, storage_path=relative, description=description,
                encryption=crypto.ALGORITHM, wrapped_key=crypto.wrap_key(master_key(), key, context=secure))
        return created

    def _scenarios(self, admin, users, files):
        rf = RequestFactory()

        def request(user, ip="203.0.113.50", path="/api/"):
            r = rf.get(path, REMOTE_ADDR=ip, HTTP_USER_AGENT="Mozilla/5.0 (demo)")
            r.user = user
            return r

        # 1. Password guessing against 'sana' -> account lock + HIGH alert
        for _ in range(5):
            r = request(users["sana"], path="/api/auth/login/")
            log = record_activity(ActivityAction.LOGIN_FAILED, request=r, user=users["sana"], status_code=401,
                                  severity="LOW", description="Failed sign-in: invalid credentials",
                                  metadata={"identifier": "sana"})
            engine.on_failed_login(r, user=users["sana"], activity=log)

        # 2. 'bilal' tries to open the payroll file -> blocked, CRITICAL alert
        payroll = files["staff-salaries.xlsx"]
        r = request(users["bilal"], ip="192.168.1.77", path=f"/api/files/{payroll.pk}/download/")
        log = record_activity(ActivityAction.FILE_ACCESS, request=r, status_code=403, severity="HIGH",
                              description=f"Denied download of '{payroll.original_filename}' (Highly confidential)")
        engine.on_denied_file_access(r, file=payroll, activity=log)

        # 3. 'hamza' exports predictions three times in an hour -> bulk export alert
        for _ in range(3):
            r = request(users["hamza"], ip="192.168.1.80", path="/api/predictions/export/")
            log = record_activity(ActivityAction.DATA_EXPORT, request=r, status_code=200, description="Exported predictions to CSV",
                                  metadata={"rows": 25})
            engine.on_export(r, rows=25, resource="predictions", activity=log)

        # 4. 'hamza' downloads ten files in a few minutes -> excessive downloads alert
        report = files["customer-survey.csv"]  # an INTERNAL file hamza is allowed to download
        for _ in range(10):
            r = request(users["hamza"], ip="192.168.1.80", path=f"/api/files/{report.pk}/download/")
            log = record_activity(ActivityAction.FILE_DOWNLOAD, request=r, status_code=200, description=f"Downloaded '{report.original_filename}'")
        engine.on_download(r, file=report, activity=log)

        # 5. 'bilal' uploads an executable renamed to .pdf -> rejected, alert
        r = request(users["bilal"], ip="192.168.1.77", path="/api/files/")
        log = record_activity(ActivityAction.FILE_UPLOAD, request=r, status_code=415, severity="MEDIUM",
                              description="Upload rejected: The content is a Windows executable, not a .pdf file.")
        engine.on_upload(r, rejected_reason="The content is a Windows executable, not a .pdf file.", activity=log)

        # 6. Sharing: ayesha sends the customer survey to sana (allowed), then tries to send the
        #    confidential Sales report to bilal in Marketing -> blocked by the policy, HIGH alert.
        from files.policy import share_decision

        survey, sales = files["customer-survey.csv"], files["q3-sales-report.pdf"]
        FileShare.objects.create(file=survey, organization_id=survey.organization_id, sender=users["ayesha"],
                                 recipient=users["sana"], message="Survey results for Monday's meeting.",
                                 expires_at=timezone.now() + timedelta(days=14), max_downloads=5)
        record_activity(ActivityAction.FILE_SHARE, request=request(users["ayesha"], ip="192.168.1.70"), status_code=201,
                        description=f"Shared '{survey.original_filename}' (Internal) with sana",
                        metadata={"file_id": survey.pk, "recipient_id": users["sana"].pk})
        allowed, reason = share_decision(users["ayesha"], users["bilal"], sales)
        if not allowed:
            r = request(users["ayesha"], ip="192.168.1.70", path=f"/api/files/{sales.pk}/share/")
            log = record_activity(ActivityAction.FILE_SHARE, request=r, status_code=403, severity="HIGH",
                                  description=f"Blocked sharing '{sales.original_filename}' with bilal: {reason}",
                                  metadata={"file_id": sales.pk, "recipient_id": users["bilal"].pk, "blocked": True})
            engine.on_share_blocked(r, file=sales, recipient=users["bilal"], reason=reason, activity=log)

        # Show the workflow: resolve the export alert with a note.
        export_alert = Alert.objects.filter(alert_type="DATA_EXPORT", user=users["hamza"]).first()
        if export_alert:
            resolve_alert(export_alert.pk, by=admin, note="Confirmed with Hamza: monthly reporting task. No leak.")

        n_alerts = Alert.objects.filter(user__in=users.values()).count()
        self.stdout.write(f"Security scenarios created {n_alerts} alert(s) through the detection engine.")
