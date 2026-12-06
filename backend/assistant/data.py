"""
Database answers for the assistant's data intents. Every function reads only what the requesting
user may see: their own rows, or (admin intents, already role-checked by the engine) the
organisation's. Replies use the same markdown subset as the knowledge base.
"""
from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from common.tenancy import tenant_filter

from .nlu import extract_prediction_fields

FIELD_LABELS = {"age": "age", "income": "income", "spending_score": "spending score", "activity_frequency": "activity"}


def _when(dt) -> str:
    return timezone.localtime(dt).strftime("%d %b %Y, %H:%M") if dt else "never"


class DjangoDataProvider:
    def __init__(self, request):
        self.request = request
        self.user = request.user

    def answer(self, intent: str, message: str):
        handler = getattr(self, intent, None)
        if handler is None:
            return "I can't answer that yet.", []
        return handler(message)

    # ------------------------------------------------------------------ user intents
    def my_persona(self, _message):
        from predictions.models import Prediction

        latest = Prediction.objects.filter(user=self.user).select_related("persona_label").first()
        if latest is None:
            return ("You haven't made a prediction yet. Try: *predict age 38 income 75000 spending 82 activity 20*.",
                    [("Predict a persona", "/predict")])
        total = Prediction.objects.filter(user=self.user).count()
        return (f"Your latest prediction was **{latest.persona_label.label}** with certainty "
                f"**{latest.confidence:.2f}** ({_when(latest.created_at)}). You have made {total} prediction(s).",
                [("Prediction history", "/predictions")])

    def predict_inline(self, message):
        from rest_framework.exceptions import ValidationError

        from common.exceptions import ModelUnavailable
        from predictions.serializers import PredictionInputSerializer
        from predictions.services import create_prediction

        fields = extract_prediction_fields(message)
        missing = [FIELD_LABELS[f] for f in FIELD_LABELS if f not in fields]
        if missing:
            return (f"I need all four values. Missing: **{', '.join(missing)}**. Example: "
                    "*predict age 38 income 75000 spending 82 activity 20*.", [("Open the prediction form", "/predict")])
        data = {**fields, "age": int(fields["age"]), "activity_frequency": int(fields["activity_frequency"]),
                "gender": self.user.gender or "PREFER_NOT_TO_SAY"}
        serializer = PredictionInputSerializer(data=data)
        if not serializer.is_valid():
            problems = "; ".join(f"{FIELD_LABELS.get(k, k)}: {v[0]}" for k, v in serializer.errors.items())
            return f"Those values are out of range ({problems}).", [("Open the prediction form", "/predict")]
        try:
            prediction = create_prediction(user=self.user, data=serializer.validated_data, request=self.request)
        except (ModelUnavailable, ValidationError):
            return "No persona model is active right now. An administrator needs to activate one.", []
        return (f"Predicted persona: **{prediction.persona_label.label}** (certainty {prediction.confidence:.2f}). "
                f"It's saved in your prediction history.", [("Prediction history", "/predictions")])

    def my_alerts(self, _message):
        from alerts.models import Alert
        from common.choices import AlertStatus

        open_alerts = Alert.objects.filter(user=self.user).exclude(status=AlertStatus.RESOLVED)
        count = open_alerts.count()
        if not count:
            return "You have **no open alerts**. 👍", [("My alerts", "/alerts")]
        lines = [f"You have **{count} open alert(s)**:"]
        lines += [f"- [{a.severity}] {a.title}" for a in open_alerts[:4]]
        return "\n".join(lines), [("My alerts", "/alerts")]

    def my_files(self, _message):
        from django.db.models import Count, Sum

        from files.models import ProtectedFile

        mine = ProtectedFile.objects.filter(owner=self.user)
        total = mine.count()
        if not total:
            return "You haven't uploaded any files yet.", [("Upload a file", "/files")]
        by_level = dict(mine.values_list("sensitivity").annotate(n=Count("id")))
        size = mine.aggregate(s=Sum("size_bytes"))["s"] or 0
        encrypted = mine.exclude(encryption="").count()
        parts = ", ".join(f"{n} {lvl.replace('_', ' ').lower()}" for lvl, n in by_level.items())
        return (f"You have **{total} file(s)** ({parts}), {size / 1024 / 1024:.1f} MB in total. "
                f"**{encrypted}** of them are encrypted with AES-256-GCM.", [("My files", "/files")])

    def my_risk(self, _message):
        from data_protection.risk import user_risk

        r = user_risk(self.user)
        lines = [f"Your risk score is **{r.score}/100** ({r.band.title()})."]
        if r.factors:
            lines += [f"- {f['factor']}: {'+' if f['points'] > 0 else ''}{f['points']}" for f in r.factors]
        else:
            lines.append("No security events in the last 30 days.")
        if not self.user.mfa_enabled:
            lines.append("Tip: turning on two-factor authentication lowers your risk score.")
        return "\n".join(lines), [("Security settings", "/settings")]

    def my_sessions(self, _message):
        from accounts.models import UserSession

        active = UserSession.objects.filter(user=self.user, revoked_at__isnull=True,
                                            last_seen_at__gte=timezone.now() - settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"])
        n = active.count()
        lines = [f"You're signed in on **{n} device(s)**:"]
        lines += [f"- {s.method}, IP {s.ip_address or 'unknown'}, last active {_when(s.last_seen_at)}" for s in active[:5]]
        return "\n".join(lines), [("Manage sessions", "/settings")]

    def my_security(self, _message):
        u = self.user
        checks = [
            ("Email verified", u.email_verified),
            ("Two-factor authentication", u.mfa_enabled),
            ("Password set", u.has_usable_password()),
        ]
        lines = ["Your account security:"] + [f"- {name}: **{'yes' if ok else 'no'}**" for name, ok in checks]
        providers = sorted({s.provider for s in u.social_accounts.all()})
        if providers:
            lines.append(f"- Linked sign-in: {', '.join(p.title() for p in providers)}")
        lines.append(f"- Last sign-in: {_when(u.last_login)}")
        if not u.mfa_enabled:
            lines.append("Turn on two-factor authentication in **Settings → Security** for the strongest protection.")
        return "\n".join(lines), [("Security settings", "/settings")]

    # ------------------------------------------------------------------ admin intents
    def admin_summary(self, _message):
        from activity.models import ActivityLog
        from alerts.models import Alert
        from common.choices import ActionTaken, ActivityAction, AlertStatus
        from data_protection.models import SecurityEvent

        since = timezone.now() - timedelta(hours=24)
        events = tenant_filter(SecurityEvent.objects.filter(timestamp__gte=since), self.user)
        alerts = tenant_filter(Alert.objects.all(), self.user)
        logs = tenant_filter(ActivityLog.objects.filter(timestamp__gte=since), self.user)
        lines = ["**Last 24 hours:**",
                 f"- Security events: **{events.count()}** ({events.filter(action_taken=ActionTaken.BLOCKED).count()} blocked)",
                 f"- New alerts: **{alerts.filter(created_at__gte=since).count()}** "
                 f"({alerts.filter(created_at__gte=since, severity__in=['HIGH', 'CRITICAL']).count()} high/critical)",
                 f"- Open alerts overall: **{alerts.exclude(status=AlertStatus.RESOLVED).count()}**",
                 f"- Failed sign-ins: **{logs.filter(action=ActivityAction.LOGIN_FAILED).count()}**",
                 f"- Successful sign-ins: **{logs.filter(action=ActivityAction.LOGIN).count()}**"]
        return "\n".join(lines), [("Alerts", "/alerts"), ("Security events", "/admin/security-events")]

    def admin_open_alerts(self, _message):
        from alerts.models import Alert
        from common.choices import AlertStatus

        rows = tenant_filter(Alert.objects.exclude(status=AlertStatus.RESOLVED).filter(severity__in=["HIGH", "CRITICAL"]),
                             self.user)
        if not rows.exists():
            return "There are **no open high or critical alerts**.", [("All alerts", "/alerts")]
        lines = [f"**{rows.count()} open high/critical alert(s):**"]
        lines += [f"- [{a.severity}] {a.title} ({a.get_status_display().lower()}, {_when(a.created_at)})" for a in rows[:6]]
        return "\n".join(lines), [("Review alerts", "/alerts")]

    def admin_risky_users(self, _message):
        from data_protection.risk import ranked_users

        rows = [r for r in ranked_users(5, viewer=self.user) if r["score"] > 0]
        if not rows:
            return "No user currently has a risk score above zero.", [("Risk & Reports", "/admin/risk")]
        lines = ["**Highest-risk users:**"]
        lines += [f"- {r['user']['username']}: **{r['score']}** ({r['band'].title()})"
                  f"{' – ' + r['factors'][0]['factor'] if r['factors'] else ''}" for r in rows]
        return "\n".join(lines), [("Risk & Reports", "/admin/risk")]

    def admin_locked_users(self, _message):
        from django.contrib.auth import get_user_model

        locked = tenant_filter(get_user_model().objects.filter(locked_until__gt=timezone.now()), self.user)
        if not locked.exists():
            return "No accounts are locked right now.", [("Users", "/admin/users")]
        lines = [f"**{locked.count()} locked account(s):**"]
        lines += [f"- {u.username} (until {timezone.localtime(u.locked_until).strftime('%H:%M')})" for u in locked[:8]]
        return "\n".join(lines), [("Unlock in Users", "/admin/users")]

    def admin_model(self, _message):
        import json

        from personas.models import ModelVersion

        mv = ModelVersion.objects.filter(is_active=True).first()
        if mv is None:
            return "No persona model is active.", [("Persona models", "/admin/models")]
        lines = [f"Active model **{mv.version}**: K-Means, k = {mv.n_clusters}, trained on {mv.trained_rows} customers.",
                 f"- Silhouette: **{mv.silhouette_score:.3f}**" if mv.silhouette_score is not None else "- Silhouette: n/a",
                 f"- Davies–Bouldin: **{mv.davies_bouldin:.3f}**" if mv.davies_bouldin is not None else "- Davies–Bouldin: n/a"]
        report = settings.ML_SAVED_MODELS_DIR / mv.artifact_dir / "supervised_comparison.json"
        if report.exists():
            data = json.loads(report.read_text())
            for m in data["models"]:
                if m["name"] in ("Logistic Regression", "Random Forest", "Decision Tree", "Linear Regression (rounded)"):
                    lines.append(f"- {m['name']}: accuracy **{m['accuracy']:.1%}**, macro-F1 {m['f1_macro']:.3f} "
                                 f"(reproducing the K-Means personas on unseen customers)")
        return "\n".join(lines), [("Persona models", "/admin/models")]

    def admin_no_2fa(self, _message):
        from django.contrib.auth import get_user_model

        members = tenant_filter(get_user_model().objects.all(), self.user)
        admins = members.filter(role="ADMIN", is_active=True)
        missing = admins.filter(mfa_enabled=False)
        active = members.filter(is_active=True)
        lines = [f"Two-factor coverage: **{active.filter(mfa_enabled=True).count()} of {active.count()}** active users.",
                 f"Administrators without 2FA: **{missing.count()} of {admins.count()}**"]
        lines += [f"- {u.username}" for u in missing[:8]]
        return "\n".join(lines), [("Users", "/admin/users")]
