from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ml_models.predict_persona import PredictorError
from personas.models import ModelVersion
from personas.services import activate_model_version, register_model_version


class Command(BaseCommand):
    help = ("Register model versions already present in saved_models/ (e.g. the one shipped with the project). "
            "Without arguments, registers every version folder found.")

    def add_arguments(self, parser):
        parser.add_argument("versions", nargs="*")
        parser.add_argument("--activate", action="store_true", help="Activate the newest registered version.")

    def handle(self, *args, **opts):
        root = settings.ML_SAVED_MODELS_DIR
        versions = opts["versions"] or sorted(p.name for p in root.glob("v*") if (p / "metadata.json").exists())
        if not versions:
            raise CommandError(f"No model versions found in {root}. Run train_persona_model first.")
        registered = []
        for version in versions:
            try:
                registered.append(register_model_version(version))
                self.stdout.write(f"Registered {version}")
            except PredictorError as exc:
                raise CommandError(f"{version}: {exc}") from exc
        if opts["activate"] or not ModelVersion.objects.filter(is_active=True).exists():
            newest = max(registered, key=lambda m: m.created_at)
            activate_model_version(newest)
            self.stdout.write(self.style.SUCCESS(f"Active model: {newest.version}"))
