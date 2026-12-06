from django.contrib import admin

from .models import Recommendation


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ("persona_key", "priority", "title", "is_active")
    list_filter = ("persona_key", "is_active")
    search_fields = ("title", "body")
