"""Phase 7-8: persona model management API and services."""
import pytest

from activity.models import ActivityLog
from conftest import HIGH_INPUT
from ml_models.predict_persona import PredictorError
from personas.models import ModelVersion, PersonaLabel
from personas.services import artifact_path, register_model_version


@pytest.mark.django_db
def test_active_labels_for_any_signed_in_user(user_client, active_model):
    data = user_client.get("/api/personas/labels/").json()["data"]
    assert data["model_version"] == "v1-test"
    assert data["feature_names"] == ["age", "income", "spending_score", "activity_frequency"]
    assert [l["key"] for l in data["labels"]] == ["low_spender", "moderate_spender", "high_spender"]


@pytest.mark.django_db
def test_active_labels_503_without_model(user_client):
    assert user_client.get("/api/personas/labels/").json()["error_code"] == "MODEL_UNAVAILABLE"


@pytest.mark.django_db
def test_my_persona_is_null_then_latest_prediction(user_client, active_model):
    assert user_client.get("/api/personas/me/").json()["data"] is None
    user_client.post("/api/predictions/", HIGH_INPUT, format="json")
    assert user_client.get("/api/personas/me/").json()["data"]["persona"]["key"] == "high_spender"


@pytest.mark.django_db
def test_model_management_is_admin_only(user_client, active_model):
    assert user_client.get("/api/personas/models/").status_code == 403
    assert user_client.post(f"/api/personas/models/{active_model.pk}/activate/").status_code == 403
    label = active_model.labels.first()
    assert user_client.patch(f"/api/personas/labels/{label.pk}/", {"label": "Hacked"}, format="json").status_code == 403


@pytest.mark.django_db
def test_models_list_hides_internal_paths(admin_client, active_model):
    data = admin_client.get("/api/personas/models/").json()["data"]
    assert data[0]["version"] == "v1-test" and data[0]["is_active"] is True
    assert "artifact_dir" not in data[0] and "metadata" not in data[0]


@pytest.mark.django_db
def test_rename_label_keeps_key_and_is_audited(admin_client, active_model):
    label = active_model.labels.get(key="high_spender")
    res = admin_client.patch(f"/api/personas/labels/{label.pk}/", {"label": "Premium Customer", "key": "changed", "color": "#123456"}, format="json")
    assert res.status_code == 200
    label.refresh_from_db()
    assert (label.label, label.key, label.color) == ("Premium Customer", "high_spender", "#123456")
    assert ActivityLog.objects.filter(action="MODEL_MANAGEMENT").exists()


@pytest.mark.django_db
def test_invalid_colour_rejected(admin_client, active_model):
    label = active_model.labels.first()
    assert admin_client.patch(f"/api/personas/labels/{label.pk}/", {"color": "red"}, format="json").status_code == 400


@pytest.mark.django_db
def test_activation_keeps_exactly_one_active(admin_client, active_model, settings):
    other = ModelVersion.objects.create(version="v0-old", n_clusters=3, trained_rows=10, artifact_dir="v1-test")
    res = admin_client.post(f"/api/personas/models/{other.pk}/activate/")
    assert res.status_code == 200
    assert list(ModelVersion.objects.filter(is_active=True).values_list("version", flat=True)) == ["v0-old"]


@pytest.mark.django_db
def test_registering_again_keeps_admin_edits(active_model):
    PersonaLabel.objects.filter(model_version=active_model, key="low_spender").update(label="Budget")
    again = register_model_version("v1-test")
    assert again.pk == active_model.pk
    assert again.labels.get(key="low_spender").label == "Budget"


def test_artifact_path_refuses_traversal(settings, tmp_path):
    settings.ML_SAVED_MODELS_DIR = tmp_path
    with pytest.raises(PredictorError):
        artifact_path("../../etc")
