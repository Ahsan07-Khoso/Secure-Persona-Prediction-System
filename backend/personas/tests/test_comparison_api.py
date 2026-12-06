"""Supervised comparison report and plots for administrators."""
import shutil
from pathlib import Path

import pytest

SHIPPED = Path(__file__).resolve().parents[2] / "ml_models" / "saved_models" / "v1-20260925-cd0affa3"


@pytest.mark.django_db
@pytest.mark.skipif(not SHIPPED.exists(), reason="shipped model missing")
def test_comparison_report_and_plots(admin_client, user_client, settings, tmp_path):
    from personas.services import activate_model_version, register_model_version

    settings.ML_SAVED_MODELS_DIR = tmp_path
    shutil.copytree(SHIPPED, tmp_path / SHIPPED.name)
    mv = register_model_version(SHIPPED.name)
    activate_model_version(mv)

    assert user_client.get(f"/api/personas/models/{mv.pk}/comparison/").status_code == 403
    report = admin_client.get(f"/api/personas/models/{mv.pk}/comparison/").json()["data"]
    assert report["best_model"] == "Logistic Regression"
    plot = admin_client.get(f"/api/personas/models/{mv.pk}/plots/supervised_comparison/")
    assert plot.status_code == 200 and plot["Content-Type"] == "image/png"
    assert admin_client.get(f"/api/personas/models/{mv.pk}/plots/..%2Fmetadata/").status_code == 404
