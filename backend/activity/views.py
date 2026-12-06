from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, viewsets

from common.permissions import OwnedQuerysetMixin

from .filters import ActivityFilter
from .models import ActivityLog
from .serializers import ActivityLogSerializer


@extend_schema_view(
    list=extend_schema(tags=["activity"], summary="Activity log (own; admins see all)"),
    retrieve=extend_schema(tags=["activity"], summary="Activity entry"),
)
class ActivityViewSet(OwnedQuerysetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Read-only by design: the audit trail can't be created, edited or deleted through the API."""

    serializer_class = ActivityLogSerializer
    queryset = ActivityLog.objects.select_related("user").order_by("-timestamp")
    filterset_class = ActivityFilter
    ordering_fields = ["timestamp", "severity", "action"]
