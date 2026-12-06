from django.contrib import admin

from .models import ProtectedFile


@admin.register(ProtectedFile)
class ProtectedFileAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "owner", "sensitivity", "security_status", "size_bytes", "uploaded_at", "is_deleted")
    list_filter = ("sensitivity", "security_status", "is_deleted")
    search_fields = ("original_filename", "owner__username", "sha256")
    list_select_related = ("owner",)
    readonly_fields = ("owner", "original_filename", "secure_filename", "mime_type", "extension", "size_bytes",
                       "sha256", "storage_path", "uploaded_at", "deleted_at", "deleted_by")

    def get_queryset(self, request):
        return ProtectedFile.all_objects.select_related("owner")

    def has_add_permission(self, request):
        return False  # uploads go through the validated API

    def has_delete_permission(self, request, obj=None):
        return False  # soft delete via the API keeps the audit trail
