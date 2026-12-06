"""Risk score formula (data_protection/risk.py). No database needed."""
from datetime import datetime, timedelta, timezone

import pytest

from data_protection.risk import EventFact, band_for, compute_score

NOW = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)


def test_clean_account_is_low_risk():
    r = compute_score(now=NOW, events=[])
    assert (r.score, r.band, r.factors) == (0, "LOW", [])


def test_recent_events_weigh_more_than_old_ones():
    fresh = compute_score(now=NOW, events=[EventFact("HIGH", NOW)])
    week_old = compute_score(now=NOW, events=[EventFact("HIGH", NOW - timedelta(days=7))])
    expired = compute_score(now=NOW, events=[EventFact("HIGH", NOW - timedelta(days=31))])
    assert fresh.score == 20 and week_old.score == 10 and expired.score == 0  # half-life of 7 days


def test_repeated_hits_raise_the_weight_up_to_double():
    once = compute_score(now=NOW, events=[EventFact("MEDIUM", NOW, hit_count=1)]).score
    many = compute_score(now=NOW, events=[EventFact("MEDIUM", NOW, hit_count=50)]).score
    assert (once, many) == (10, 20)


def test_attack_scenario_reaches_high_band_and_explains_itself():
    r = compute_score(now=NOW, events=[EventFact("HIGH", NOW, hit_count=3), EventFact("CRITICAL", NOW - timedelta(hours=2))],
                      open_alerts=2, locked=True, failed_logins_24h=6)
    assert r.band == "HIGH" and r.score == 100  # capped
    names = {f["factor"] for f in r.factors}
    assert {"Recent security events", "Open alerts", "Account locked", "Failed sign-ins (24 h)"} <= names


def test_capped_contributions():
    r = compute_score(now=NOW, events=[], open_alerts=10, failed_logins_24h=40)
    points = {f["factor"]: f["points"] for f in r.factors}
    assert points["Open alerts"] == 20 and points["Failed sign-ins (24 h)"] == 10


def test_two_factor_lowers_risk_and_unprotected_admins_raise_it():
    assert compute_score(now=NOW, events=[], is_admin=True).score == 10
    assert compute_score(now=NOW, events=[], is_admin=True, mfa_enabled=True).score == 0
    assert compute_score(now=NOW, events=[EventFact("MEDIUM", NOW)], mfa_enabled=True).score == 0  # never below 0


@pytest.mark.parametrize("score,band", [(0, "LOW"), (19, "LOW"), (20, "GUARDED"), (44, "GUARDED"),
                                        (45, "ELEVATED"), (69, "ELEVATED"), (70, "HIGH"), (100, "HIGH")])
def test_bands(score, band):
    assert band_for(score) == band
