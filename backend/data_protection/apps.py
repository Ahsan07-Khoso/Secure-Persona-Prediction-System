from django.apps import AppConfig
from django.db import connections
from django.db.models.signals import post_migrate


def seed_default_rules(sender, **kwargs):
    """Insert any missing default rules after `migrate`. Never overwrites an admin's edits."""
    from .defaults import DEFAULT_RULES
    from .models import DetectionRule

    using = kwargs.get("using", "default")
    if DetectionRule._meta.db_table not in connections[using].introspection.table_names():
        return  # table not migrated yet (e.g. `migrate <other_app>`)

    for rule in DEFAULT_RULES:
        DetectionRule.objects.using(using).get_or_create(code=rule["code"], organization=None, defaults={k: v for k, v in rule.items() if k != "code"})


class DataProtectionConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "data_protection"
    verbose_name = "Data Protection"

    def ready(self):
        post_migrate.connect(seed_default_rules, sender=self)
