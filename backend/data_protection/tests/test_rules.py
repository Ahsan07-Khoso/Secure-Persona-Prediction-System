import pytest

from data_protection.apps import seed_default_rules
from data_protection.defaults import DEFAULT_RULES
from data_protection.models import DetectionRule, RuleCode, SecurityEvent


@pytest.mark.django_db
def test_every_rule_is_seeded_by_migrate():
    assert set(DetectionRule.objects.values_list("code", flat=True)) == set(RuleCode.values)
    assert len(DEFAULT_RULES) == len(RuleCode.values)


@pytest.mark.django_db
def test_seeding_again_keeps_admin_changes():
    DetectionRule.objects.filter(code="EXCESSIVE_DOWNLOADS").update(threshold=25)
    seed_default_rules(sender=None)
    assert DetectionRule.objects.get(code="EXCESSIVE_DOWNLOADS").threshold == 25


@pytest.mark.django_db
def test_event_exposes_rule_code(user):
    rule = DetectionRule.objects.get(code="FAILED_LOGIN_BURST")
    event = SecurityEvent.objects.create(user=user, rule=rule, event_type="MULTIPLE_FAILED_ATTEMPTS",
                                         severity="HIGH", description="5 failed sign-ins")
    assert event.rule_code == "FAILED_LOGIN_BURST"
    assert event.status == "OPEN" and event.action_taken == "LOGGED" and event.hit_count == 1
