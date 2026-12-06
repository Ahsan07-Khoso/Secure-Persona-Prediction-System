from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from common.responses import ok

from .serializers import RecommendationSerializer
from .services import recommendations_for


class MyRecommendationsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["recommendations"], summary="Recommendations for my latest persona",
                   responses={200: RecommendationSerializer(many=True)})
    def get(self, request):
        profile = getattr(request.user, "persona_profile", None)
        prediction = profile.current_prediction if profile else None
        key = prediction.persona_label.key if prediction else None
        return ok(RecommendationSerializer(recommendations_for(key), many=True).data)
