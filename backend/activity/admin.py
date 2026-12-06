from django.contrib import admin

from .models import ActivityLog


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    """Read-only in the admin site: the audit trail must not be edited."""

    list_display = ("timestamp", "user", "action", "severity", "ip_address", "status_code")
    list_filter = ("action", "severity")
    search_fields = ("user__username", "description", "ip_address", "endpoint")
    list_select_related = ("user",)
    date_hierarchy = "timestamp"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
