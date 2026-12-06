import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from personas.models import ModelVersion, PersonaLabel


@pytest.mark.django_db
def test_one_label_per_cluster(model_version):
    with pytest.raises(IntegrityError):
        PersonaLabel.objects.create(model_version=model_version, cluster_id=0, key="dup", label="Duplicate")


@pytest.mark.django_db
def test_label_colour_must_be_hex(model_version):
    label = model_version.labels.first()
    label.color = "red"
    with pytest.raises(ValidationError):
        label.full_clean()


@pytest.mark.django_db
def test_get_active_returns_active_version_with_labels(model_version):
    ModelVersion.objects.create(version="v-old", n_clusters=3, trained_rows=10, artifact_dir="v-old")
    active = ModelVersion.get_active()
    assert active == model_version
    assert [l.key for l in active.labels.all()] == ["low_spender", "moderate_spender", "high_spender"]
