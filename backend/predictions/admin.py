from django.contrib import admin

from .models import Prediction


@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "persona_label", "confidence", "model_version")
    list_filter = ("model_version",)
    search_fields = ("user__username",)
    list_select_related = ("user", "persona_label", "model_version")
    readonly_fields = [f.name for f in Prediction._meta.fields]
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False
