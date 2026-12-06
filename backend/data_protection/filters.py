import django_filters
from django.db.models import Q

from .models import SecurityEvent


class SecurityEventFilter(django_filters.FilterSet):
    event_type = django_filters.CharFilter(field_name="event_type")
    severity = django_filters.CharFilter(field_name="severity")
    status = django_filters.CharFilter(field_name="status")
    user = django_filters.NumberFilter(field_name="user_id")
    date_from = django_filters.DateFilter(field_name="timestamp", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="timestamp", lookup_expr="date__lte")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = SecurityEvent
        fields = ["event_type", "severity", "status", "user", "date_from", "date_to"]

    def filter_search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(description__icontains=value) | Q(source_ip__icontains=value)
                               | Q(resource__icontains=value) | Q(user__username__icontains=value))
