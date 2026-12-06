from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError

from predictions.models import Prediction


def make(user, mv, **overrides):
    values = dict(user=user, model_version=mv, persona_label=mv.labels.get(cluster_id=2), age=32, gender="FEMALE",
                  income=Decimal("65000"), spending_score=Decimal("72"), activity_frequency=14,
                  cluster_id=2, confidence=0.61, distance_to_centroid=0.8)
    values.update(overrides)
    return Prediction(**values)


@pytest.mark.django_db
def test_valid_prediction_passes_validation(user, model_version):
    make(user, model_version).full_clean()


@pytest.mark.django_db
@pytest.mark.parametrize("field,value", [("age", 17), ("spending_score", Decimal("101")), ("confidence", 1.5)])
def test_out_of_range_values_rejected(user, model_version, field, value):
    with pytest.raises(ValidationError):
        make(user, model_version, **{field: value}).full_clean()


@pytest.mark.django_db
def test_model_version_in_use_cannot_be_deleted(user, model_version):
    make(user, model_version).save()
    with pytest.raises(ProtectedError):
        model_version.delete()
