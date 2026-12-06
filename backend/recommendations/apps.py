from django.apps import AppConfig
from django.db import connections
from django.db.models.signals import post_migrate


def seed_default_recommendations(sender, **kwargs):
    """Insert starter recommendations only when the table is empty (admin edits are kept)."""
    from .defaults import DEFAULT_RECOMMENDATIONS
    from .models import Recommendation

    using = kwargs.get("using", "default")
    if Recommendation._meta.db_table not in connections[using].introspection.table_names():
        return  # table not migrated yet (e.g. `migrate <other_app>`)

    if Recommendation.objects.using(using).exists():
        return
    Recommendation.objects.using(using).bulk_create(
        Recommendation(persona_key=k, priority=p, title=t, body=b) for k, p, t, b in DEFAULT_RECOMMENDATIONS
    )


class RecommendationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "recommendations"
    verbose_name = "Recommendations"

    def ready(self):
        post_migrate.connect(seed_default_recommendations, sender=self)
