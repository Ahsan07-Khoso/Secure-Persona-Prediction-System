from rest_framework import serializers

from activity.serializers import user_ref

from .models import Alert


class AlertSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    acknowledged_by = serializers.SerializerMethodField()
    resolved_by = serializers.SerializerMethodField()

    class Meta:
        model = Alert
        fields = ["id", "user", "alert_type", "title", "message", "severity", "status", "security_event",
                  "created_at", "acknowledged_at", "acknowledged_by", "resolved_at", "resolved_by", "resolution_note"]
        read_only_fields = fields

    def get_user(self, obj):
        return user_ref(obj.user)

    def get_acknowledged_by(self, obj):
        return user_ref(obj.acknowledged_by)

    def get_resolved_by(self, obj):
        return user_ref(obj.resolved_by)


class ResolveSerializer(serializers.Serializer):
    resolution_note = serializers.CharField(max_length=2000, allow_blank=True, required=False, default="")
