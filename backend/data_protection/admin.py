from django.contrib import admin

from .models import DetectionRule, SecurityEvent


@admin.register(DetectionRule)
class DetectionRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "threshold", "window_minutes", "cooldown_minutes", "severity", "is_enabled", "updated_at")
    list_filter = ("is_enabled", "severity")
    readonly_fields = ("code", "updated_by", "updated_at")

    def has_add_permission(self, request):
        return False  # rules are defined in code; only thresholds are tuned

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(SecurityEvent)
class SecurityEventAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "event_type", "severity", "user", "source_ip", "status", "action_taken", "hit_count")
    list_filter = ("event_type", "severity", "status", "action_taken")
    search_fields = ("user__username", "source_ip", "resource", "description")
    list_select_related = ("user", "rule")
    readonly_fields = [f.name for f in SecurityEvent._meta.fields if f.name != "status"]
    date_hierarchy = "timestamp"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
