"""Shared pytest fixtures."""
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

PASSWORD = "S3cure!pass-2026"


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache; start every test clean."""
    cache.clear()
    yield


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user("ali", "ali@example.com", PASSWORD, first_name="Ali")


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user("sara", "sara@example.com", PASSWORD)


@pytest.fixture
def admin_user(django_user_model):
    return django_user_model.objects.create_user("admin1", "admin@example.com", PASSWORD, role="ADMIN")


@pytest.fixture
def user_client(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def admin_client(admin_user):
    client = APIClient()
    client.force_authenticate(admin_user)
    return client


@pytest.fixture
def model_version(db):
    from personas.models import ModelVersion, PersonaLabel

    mv = ModelVersion.objects.create(version="v-test", n_clusters=3, trained_rows=100,
                                     feature_names=["age", "income", "spending_score", "activity_frequency"],
                                     artifact_dir="v-test", is_active=True)
    for i, (key, label) in enumerate([("low_spender", "Low Spender"), ("moderate_spender", "Moderate Spender"),
                                      ("high_spender", "High Spender")]):
        PersonaLabel.objects.create(model_version=mv, cluster_id=i, key=key, label=label)
    return mv


@pytest.fixture
def active_model(db, settings, tmp_path):
    """
    A tiny 3-persona model written to a temp folder and registered through the real services.
    Scaled centroids: low = (0,-1,-1,-1), moderate = origin, high = (0,1,1,1).
    """
    import json

    from personas.services import activate_model_version, register_model_version

    settings.ML_SAVED_MODELS_DIR = tmp_path
    folder = tmp_path / "v1-test"
    folder.mkdir()
    labels = [
        {"cluster_id": 0, "key": "low_spender", "label": "Low Spender", "color": "#f59e0b", "description": "Low"},
        {"cluster_id": 1, "key": "moderate_spender", "label": "Moderate Spender", "color": "#3b82f6", "description": "Moderate"},
        {"cluster_id": 2, "key": "high_spender", "label": "High Spender", "color": "#10b981", "description": "High"},
    ]
    (folder / "metadata.json").write_text(json.dumps({
        "version": "v1-test", "algorithm": "kmeans",
        "feature_names": ["age", "income", "spending_score", "activity_frequency"],
        "scaler": {"mean": [45, 50000, 50, 12], "scale": [12, 20000, 28, 7]},
        "centroids_scaled": [[0, -1, -1, -1], [0, 0, 0, 0], [0, 1, 1, 1]],
        "k_selection": {"chosen_k": 3}, "trained_rows": 100,
        "evaluation": {"silhouette": 0.4, "davies_bouldin": 0.9, "inertia": 123.0},
        "default_labels": labels,
    }))
    mv = register_model_version("v1-test")
    return activate_model_version(mv)


HIGH_INPUT = {"age": 45, "gender": "FEMALE", "income": 70000, "spending_score": 78, "activity_frequency": 19}
