from rest_framework import serializers

from .models import ActivityLog


def user_ref(user):
    return {"id": user.pk, "username": user.username} if user else None


class ActivityLogSerializer(serializers.ModelSerializer):
    """Metadata stays server-side (it's redacted, but it's internal detail)."""

    user = serializers.SerializerMethodField()

    class Meta:
        model = ActivityLog
        fields = ["id", "user", "action", "description", "severity", "ip_address", "user_agent", "endpoint",
                  "http_method", "status_code", "timestamp"]
        read_only_fields = fields

    def get_user(self, obj):
        return user_ref(obj.user)
