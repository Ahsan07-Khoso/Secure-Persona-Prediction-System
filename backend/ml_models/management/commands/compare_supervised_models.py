"""Train Decision Tree / Random Forest on the K-Means personas and save the comparison report."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ml_models.supervised_comparison import compare
from personas.models import ModelVersion


class Command(BaseCommand):
    help = "Compare supervised classifiers (Decision Tree, Random Forest) against the active K-Means personas."

    def add_arguments(self, parser):
        parser.add_argument("--version", help="Model version folder (default: the active model).")
        parser.add_argument("--data", default=str(settings.ML_RAW_DATA_DIR / "marketing_campaign.csv"))

    def handle(self, *args, version=None, data=None, **options):
        mv = (ModelVersion.objects.filter(version=version).first() if version
              else ModelVersion.objects.filter(is_active=True).first())
        if mv is None:
            raise CommandError("No model version found. Run register_persona_model first.")
        report = compare(settings.ML_SAVED_MODELS_DIR / mv.artifact_dir, data)
        self.stdout.write(f"Model {mv.version}: {report['rows']} customers ({report['train_rows']} train / {report['test_rows']} test)")
        for m in report["models"]:
            self.stdout.write(f"  {m['name']:<40} accuracy {m['accuracy']:.3f}  macro-F1 {m['f1_macro']:.3f}  "
                              f"5-fold CV {m['cv_accuracy_mean']:.3f} ± {m['cv_accuracy_std']:.3f}")
        self.stdout.write(self.style.SUCCESS(f"Best: {report['best_model']}. Report saved next to the model."))
