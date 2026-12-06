from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ml_models.preprocess import DatasetError
from ml_models.train_persona_model import print_summary, train
from personas.models import ModelVersion
from personas.services import activate_model_version, register_model_version


class Command(BaseCommand):
    help = "Train a new K-Means persona model version, register it, and optionally activate it."

    def add_arguments(self, parser):
        parser.add_argument("--data", default=str(settings.ML_RAW_DATA_DIR / "marketing_campaign.csv"))
        parser.add_argument("--profile", default="customer_personality")
        parser.add_argument("--k", type=int, help="Force the number of clusters.")
        parser.add_argument("--activate", action="store_true", help="Make the new version active.")

    def handle(self, *args, **opts):
        try:
            result = train(opts["data"], opts["profile"], opts["k"], out_root=settings.ML_SAVED_MODELS_DIR)
        except (DatasetError, FileNotFoundError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        print_summary(result)
        mv = register_model_version(result.version)
        if opts["activate"] or not ModelVersion.objects.filter(is_active=True).exists():
            activate_model_version(mv)
            self.stdout.write(self.style.SUCCESS(f"Registered and activated {mv.version}."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Registered {mv.version} (not active; activate it in the admin UI)."))
