"""
User risk scoring (0-100), in the style of UEBA products (user and entity behaviour analytics).

The score is deliberately *explainable*: every point comes from a listed factor, so an
administrator can see why someone is high-risk, and a user can see what to fix.

  Security events (last 30 days)  severity weight x recency decay (half-life 7 days) x repeat factor
  Open alerts                     +5 each, at most +20
  Account currently locked        +15
  Failed sign-ins (last 24 h)     +2 each, at most +10
  Administrator without 2FA       +10  (privileged account, weaker protection)
  2FA turned on                   -10  (good security hygiene)

Bands: 0-19 Low, 20-44 Guarded, 45-69 Elevated, 70-100 High.

`compute_score` is pure (no Django) so the formula is unit-tested on its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

SEVERITY_POINTS = {"LOW": 4, "MEDIUM": 10, "HIGH": 20, "CRITICAL": 35}
HALF_LIFE_DAYS = 7
WINDOW_DAYS = 30
BANDS = [(70, "HIGH"), (45, "ELEVATED"), (20, "GUARDED"), (0, "LOW")]


@dataclass
class EventFact:
    severity: str
    timestamp: datetime
    hit_count: int = 1
    title: str = ""


@dataclass
class RiskResult:
    score: int
    band: str
    factors: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"score": self.score, "band": self.band, "factors": self.factors}


def band_for(score: int) -> str:
    return next(name for floor, name in BANDS if score >= floor)


def compute_score(*, now: datetime, events: list[EventFact], open_alerts: int = 0, locked: bool = False,
                  failed_logins_24h: int = 0, mfa_enabled: bool = False, is_admin: bool = False) -> RiskResult:
    factors: list[dict] = []
    event_points = 0.0
    for e in events:
        age_days = max((now - e.timestamp).total_seconds() / 86400, 0.0)
        if age_days > WINDOW_DAYS:
            continue
        decay = 0.5 ** (age_days / HALF_LIFE_DAYS)
        repeat = 1 + min(max(e.hit_count - 1, 0), 4) * 0.25  # repeats raise the weight, up to x2
        event_points += SEVERITY_POINTS.get(e.severity, 0) * decay * repeat
    if event_points:
        factors.append({"factor": "Recent security events", "points": round(event_points, 1),
                        "detail": f"{len([e for e in events if (now - e.timestamp) <= timedelta(days=WINDOW_DAYS)])} event(s) in {WINDOW_DAYS} days, recent ones weigh more"})
    if open_alerts:
        factors.append({"factor": "Open alerts", "points": min(open_alerts * 5, 20), "detail": f"{open_alerts} not yet resolved"})
    if locked:
        factors.append({"factor": "Account locked", "points": 15, "detail": "locked after repeated failed sign-ins"})
    if failed_logins_24h:
        factors.append({"factor": "Failed sign-ins (24 h)", "points": min(failed_logins_24h * 2, 10),
                        "detail": f"{failed_logins_24h} failed attempt(s)"})
    if is_admin and not mfa_enabled:
        factors.append({"factor": "Administrator without 2FA", "points": 10, "detail": "privileged account protected by a password only"})
    if mfa_enabled:
        factors.append({"factor": "Two-factor authentication on", "points": -10, "detail": "reduces account-takeover risk"})
    total = sum(f["points"] for f in factors)
    score = int(round(max(0, min(100, total))))
    return RiskResult(score=score, band=band_for(score), factors=factors)


# ----------------------------------------------------------------------------- database wrappers
def user_risk(user, *, now=None) -> RiskResult:
    from django.utils import timezone

    from activity.models import ActivityLog
    from alerts.models import Alert
    from common.choices import ActivityAction, AlertStatus

    from .models import SecurityEvent

    now = now or timezone.now()
    since = now - timedelta(days=WINDOW_DAYS)
    events = [EventFact(severity=e.severity, timestamp=e.last_seen_at or e.timestamp, hit_count=e.hit_count)
              for e in SecurityEvent.objects.filter(user=user, timestamp__gte=since).only("severity", "timestamp", "last_seen_at", "hit_count")]
    return compute_score(
        now=now, events=events,
        open_alerts=Alert.objects.filter(user=user).exclude(status=AlertStatus.RESOLVED).count(),
        locked=user.is_locked,
        failed_logins_24h=ActivityLog.objects.filter(user=user, action=ActivityAction.LOGIN_FAILED,
                                                     timestamp__gte=now - timedelta(hours=24)).count(),
        mfa_enabled=user.mfa_enabled, is_admin=user.role == "ADMIN",
    )


def ranked_users(limit: int = 20, *, viewer=None) -> list[dict]:
    """Users with recent security signals, highest risk first, within the viewer's organisation."""
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    from django.utils import timezone

    from common.tenancy import tenant_filter

    now = timezone.now()
    since = now - timedelta(days=WINDOW_DAYS)
    User = get_user_model()
    users = tenant_filter(User.objects.all(), viewer) if viewer is not None else User.objects.all()
    candidates = (users.filter(Q(security_events__timestamp__gte=since) | Q(locked_until__gt=now) |
                                      Q(role="ADMIN", mfa_enabled=False))
                  .distinct()[:500])
    rows = []
    for u in candidates:
        r = user_risk(u, now=now)
        rows.append({"user": {"id": u.pk, "username": u.username, "email": u.email, "role": u.role,
                              "department": u.department}, **r.as_dict()})
    rows.sort(key=lambda row: row["score"], reverse=True)
    return rows[:limit]
