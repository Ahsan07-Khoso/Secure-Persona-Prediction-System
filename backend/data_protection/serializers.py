from rest_framework import serializers

from activity.serializers import user_ref
from common.choices import EventStatus

from .models import DetectionRule, SecurityEvent


class SecurityEventSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    rule_code = serializers.CharField(read_only=True)

    class Meta:
        model = SecurityEvent
        fields = ["id", "user", "event_type", "resource", "severity", "description", "source_ip", "status",
                  "action_taken", "rule_code", "hit_count", "timestamp", "last_seen_at"]
        read_only_fields = fields

    def get_user(self, obj):
        return user_ref(obj.user)


class EventStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=EventStatus.choices)


class DetectionRuleSerializer(serializers.ModelSerializer):
    # "ORGANIZATION": this company's own tuned copy; "DEFAULT": the platform default (copied on first change).
    scope = serializers.SerializerMethodField()

    class Meta:
        model = DetectionRule
        fields = ["id", "code", "name", "description", "threshold", "window_minutes", "cooldown_minutes", "severity",
                  "is_enabled", "parameters", "updated_at", "scope"]
        read_only_fields = ["id", "code", "name", "description", "parameters", "updated_at", "scope"]
        extra_kwargs = {
            "threshold": {"min_value": 1, "max_value": 10000},
            "window_minutes": {"min_value": 1, "max_value": 10080},
            "cooldown_minutes": {"min_value": 0, "max_value": 10080},
        }

    def get_scope(self, obj) -> str:
        return "ORGANIZATION" if obj.organization_id else "DEFAULT"


class BehaviorProfileSerializer(serializers.Serializer):
    user = serializers.DictField()
    window_hours = serializers.IntegerField()
    indicators = serializers.DictField(child=serializers.IntegerField())
    anomaly_score = serializers.FloatField(allow_null=True)
    baseline = serializers.DictField(allow_null=True)
    flags = serializers.ListField(child=serializers.CharField())
