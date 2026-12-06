from rest_framework.routers import SimpleRouter

from .views import PredictionViewSet

app_name = "predictions"
router = SimpleRouter()
router.register("", PredictionViewSet, basename="prediction")
urlpatterns = router.urls
