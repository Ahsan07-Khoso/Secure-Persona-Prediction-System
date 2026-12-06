from django.contrib import admin

from .models import Alert


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("created_at", "title", "severity", "status", "user", "resolved_at")
    list_filter = ("severity", "status", "alert_type")
    search_fields = ("title", "message", "user__username")
    list_select_related = ("user",)
    readonly_fields = ("user", "security_event", "related_activity", "alert_type", "title", "message", "severity",
                       "acknowledged_by", "acknowledged_at", "resolved_by", "resolved_at", "created_at")
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
