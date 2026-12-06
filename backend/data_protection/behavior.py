"""
Behaviour analysis: per-user indicators and a statistical anomaly score.

Indicators count the user's recorded actions in a window (default 24 h). The anomaly score is a
z-score comparing the user's action count in the most recent hour with THEIR OWN hourly baseline
over the previous `baseline_days`, so a busy analyst and a quiet user are each judged against
their normal behaviour, not against each other:

    z = (count_last_hour - mean_hourly) / std_hourly

It is None until the user has at least `min_history_days` of history, because a baseline built on
a day or two of data would flag almost everything.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import timedelta

from django.db.models import Count, Min, Q
from django.utils import timezone

from activity.models import ActivityLog
from common.choices import ActivityAction


@dataclass
class BehaviorProfile:
    user_id: int
    window_hours: int
    indicators: dict[str, int]
    anomaly_score: float | None
    baseline: dict[str, float] | None
    flags: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def indicators(user, hours: int = 24) -> dict[str, int]:
    since = timezone.now() - timedelta(hours=hours)
    qs = ActivityLog.objects.filter(user=user, timestamp__gte=since)
    counts = qs.aggregate(
        logins=Count("id", filter=Q(action=ActivityAction.LOGIN)),
        failed_logins=Count("id", filter=Q(action=ActivityAction.LOGIN_FAILED)),
        downloads=Count("id", filter=Q(action=ActivityAction.FILE_DOWNLOAD)),
        uploads=Count("id", filter=Q(action=ActivityAction.FILE_UPLOAD)),
        file_accesses=Count("id", filter=Q(action__in=[ActivityAction.FILE_ACCESS, ActivityAction.FILE_DOWNLOAD])),
        predictions=Count("id", filter=Q(action=ActivityAction.PREDICTION)),
        exports=Count("id", filter=Q(action=ActivityAction.DATA_EXPORT)),
        rejected_requests=Count("id", filter=Q(action=ActivityAction.UNAUTHORIZED_REQUEST)),
        total_requests=Count("id"),  # recorded actions, not raw HTTP requests
        distinct_ips=Count("ip_address", distinct=True),
    )
    return {k: int(v or 0) for k, v in counts.items()}


def hourly_baseline(user, baseline_days: int, min_history_days: int) -> dict[str, float] | None:
    """Mean and standard deviation of actions per hour over the baseline period (zero hours included)."""
    now = timezone.now()
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    start = current_hour - timedelta(days=baseline_days)
    first = ActivityLog.objects.filter(user=user).aggregate(first=Min("timestamp"))["first"]
    if first is None or first > now - timedelta(days=min_history_days):
        return None
    start = max(start, first.replace(minute=0, second=0, microsecond=0))
    hours = int((current_hour - start).total_seconds() // 3600)
    if hours < 24:
        return None
    timestamps = ActivityLog.objects.filter(user=user, timestamp__gte=start, timestamp__lt=current_hour).values_list("timestamp", flat=True)
    buckets = [0] * hours
    for ts in timestamps:  # bucketed in Python: portable across MySQL and SQLite
        buckets[min(int((ts - start).total_seconds() // 3600), hours - 1)] += 1
    mean = sum(buckets) / hours
    std = math.sqrt(sum((b - mean) ** 2 for b in buckets) / hours)
    return {"mean_hourly": round(mean, 4), "std_hourly": round(std, 4), "hours": hours}


def analyse(user, *, window_hours: int = 24, baseline_days: int = 14, min_history_days: int = 7) -> BehaviorProfile:
    ind = indicators(user, window_hours)
    baseline = hourly_baseline(user, baseline_days, min_history_days)
    last_hour = ActivityLog.objects.filter(user=user, timestamp__gte=timezone.now() - timedelta(hours=1)).count()
    score = None
    if baseline is not None:
        # A small floor on std stops a perfectly regular user from producing infinite scores.
        score = round((last_hour - baseline["mean_hourly"]) / max(baseline["std_hourly"], 0.5), 2)

    flags = []
    if ind["failed_logins"]:
        flags.append(f"{ind['failed_logins']} failed sign-in(s) in the last {window_hours} h")
    if ind["rejected_requests"]:
        flags.append(f"{ind['rejected_requests']} rejected request(s) in the last {window_hours} h")
    if ind["distinct_ips"] > 3:
        flags.append(f"Activity from {ind['distinct_ips']} different IP addresses")
    if ind["exports"]:
        flags.append(f"{ind['exports']} data export(s)")
    if score is not None and score >= 3:
        flags.append(f"Last hour is {score} standard deviations above this user's normal activity")
    return BehaviorProfile(user_id=user.pk, window_hours=window_hours, indicators=ind, anomaly_score=score,
                           baseline=baseline, flags=flags)
