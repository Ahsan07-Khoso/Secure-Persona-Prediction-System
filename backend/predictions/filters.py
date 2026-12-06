import django_filters
from django.db.models import Q

from .models import Prediction


class PredictionFilter(django_filters.FilterSet):
    persona = django_filters.CharFilter(field_name="persona_label__key")
    user = django_filters.NumberFilter(field_name="user_id")
    date_from = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = Prediction
        fields = ["persona", "user", "date_from", "date_to"]

    def filter_search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(user__username__icontains=value) | Q(persona_label__label__icontains=value))
