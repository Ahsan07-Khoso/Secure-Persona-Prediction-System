import pytest

from recommendations.models import Recommendation


@pytest.mark.django_db
def test_starter_recommendations_seeded_for_default_personas():
    keys = set(Recommendation.objects.values_list("persona_key", flat=True))
    assert keys == {"low_spender", "moderate_spender", "high_spender"}
