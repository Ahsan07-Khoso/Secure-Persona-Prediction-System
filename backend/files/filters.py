import django_filters
from django.db.models import Q

from .models import ProtectedFile


class FileFilter(django_filters.FilterSet):
    sensitivity = django_filters.CharFilter(field_name="sensitivity")
    owner = django_filters.NumberFilter(field_name="owner_id")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = ProtectedFile
        fields = ["sensitivity", "owner"]

    def filter_search(self, queryset, name, value):
        value = value.strip()
        if not value:
            return queryset
        return queryset.filter(Q(original_filename__icontains=value) | Q(description__icontains=value)
                               | Q(owner__username__icontains=value))
