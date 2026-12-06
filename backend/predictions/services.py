"""Creating predictions: validate -> active model -> nearest centroid -> store -> audit."""
from django.db import transaction

from activity.services import record_activity
from common.choices import ActivityAction
from personas.models import PersonaLabel, PersonaProfile
from personas.services import get_active_model

from .models import Prediction


@transaction.atomic
def create_prediction(*, user, data: dict, request=None) -> Prediction:
    model_version, predictor = get_active_model()
    features = {name: float(data[name]) for name in predictor.feature_names}
    output = predictor.predict(features)
    label = PersonaLabel.objects.get(model_version=model_version, cluster_id=output.cluster_id)

    prediction = Prediction.objects.create(
        user=user, organization_id=getattr(user, "organization_id", None), model_version=model_version, persona_label=label,
        age=data["age"], gender=data["gender"], income=data["income"], spending_score=data["spending_score"],
        activity_frequency=data["activity_frequency"],
        cluster_id=output.cluster_id, confidence=output.certainty, distance_to_centroid=output.distance,
    )
    PersonaProfile.objects.update_or_create(user=user, defaults={"current_prediction": prediction})
    record_activity(ActivityAction.PREDICTION, request=request, user=user, status_code=201,
                    description=f"Predicted persona: {label.label}",
                    metadata={"prediction_id": prediction.pk, "model_version": model_version.version,
                              "persona": label.key, "certainty": output.certainty})
    return prediction
