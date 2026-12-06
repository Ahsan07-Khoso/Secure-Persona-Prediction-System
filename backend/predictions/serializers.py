from decimal import Decimal

from rest_framework import serializers

from common.choices import Gender

from .models import Prediction


class PredictionInputSerializer(serializers.Serializer):
    """Ranges mirror the cleaned training data (docs/ML_DATA_SPEC.md) and the frontend form."""

    age = serializers.IntegerField(min_value=18, max_value=100)
    gender = serializers.ChoiceField(choices=Gender.choices)  # stored, not used by the model (Decision D4)
    income = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("1"), max_value=Decimal("10000000"))
    spending_score = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("1"), max_value=Decimal("100"))
    activity_frequency = serializers.IntegerField(min_value=0, max_value=1000)


class PredictionSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    input = serializers.SerializerMethodField()
    persona = serializers.SerializerMethodField()
    model_version = serializers.CharField(source="model_version.version")

    class Meta:
        model = Prediction
        fields = ["id", "user", "input", "persona", "cluster_id", "confidence", "model_version", "created_at"]

    def get_user(self, obj):
        return {"id": obj.user_id, "username": obj.user.username}

    def get_input(self, obj):
        return {"age": obj.age, "gender": obj.gender, "income": float(obj.income),
                "spending_score": float(obj.spending_score), "activity_frequency": obj.activity_frequency}

    def get_persona(self, obj):
        label = obj.persona_label
        return {"key": label.key, "label": label.label, "color": label.color}
