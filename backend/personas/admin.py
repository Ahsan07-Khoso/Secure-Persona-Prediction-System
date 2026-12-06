from django.contrib import admin

from .models import ModelVersion, PersonaLabel, PersonaProfile


class PersonaLabelInline(admin.TabularInline):
    model = PersonaLabel
    extra = 0
    fields = ("cluster_id", "key", "label", "description", "color")
    readonly_fields = ("cluster_id", "key")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ModelVersion)
class ModelVersionAdmin(admin.ModelAdmin):
    list_display = ("version", "n_clusters", "silhouette_score", "trained_rows", "is_active", "created_at")
    readonly_fields = [f.name for f in ModelVersion._meta.fields if f.name != "is_active"]
    inlines = [PersonaLabelInline]

    def has_add_permission(self, request):
        return False  # versions are created by the training command


@admin.register(PersonaProfile)
class PersonaProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "current_prediction", "updated_at")
    list_select_related = ("user", "current_prediction")
    readonly_fields = ("user", "current_prediction", "updated_at")
