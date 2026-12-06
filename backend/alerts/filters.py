import django_filters
from django.db.models import Q

from .models import Alert


class AlertFilter(django_filters.FilterSet):
    severity = django_filters.CharFilter(field_name="severity")
    status = django_filters.CharFilter(field_name="status")
    alert_type = django_filters.CharFilter(field_name="alert_type")
    user = django_filters.NumberFilter(field_name="user_id")
    date_from = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = Alert
        fields = ["severity", "status", "alert_type", "user", "date_from", "date_to"]

    def filter_search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(title__icontains=value) | Q(message__icontains=value) | Q(user__username__icontains=value))
