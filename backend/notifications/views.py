"""Outbound email log for administrators (/api/notifications/emails/)."""
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, serializers, viewsets

from common.permissions import IsAdmin
from common.tenancy import tenant_filter

from .models import EmailLog


class EmailLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailLog
        fields = ["id", "kind", "to_email", "subject", "status", "error", "related_alert_id", "created_at", "sent_at"]
        read_only_fields = fields


@extend_schema_view(list=extend_schema(tags=["notifications"], summary="Emails sent by the system"))
class EmailLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdmin]
    serializer_class = EmailLogSerializer
    queryset = EmailLog.objects.all()
    filterset_fields = ["kind", "status"]
    search_fields = ["to_email", "subject"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        return tenant_filter(super().get_queryset(), self.request.user)
