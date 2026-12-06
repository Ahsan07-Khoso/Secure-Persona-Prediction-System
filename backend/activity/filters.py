import django_filters
from django.db.models import Q

from .models import ActivityLog


class ActivityFilter(django_filters.FilterSet):
    action = django_filters.CharFilter(field_name="action")
    severity = django_filters.CharFilter(field_name="severity")
    user = django_filters.NumberFilter(field_name="user_id")
    date_from = django_filters.DateFilter(field_name="timestamp", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="timestamp", lookup_expr="date__lte")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = ActivityLog
        fields = ["action", "severity", "user", "date_from", "date_to"]

    def filter_search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(description__icontains=value) | Q(ip_address__icontains=value)
                               | Q(user__username__icontains=value) | Q(endpoint__icontains=value))
