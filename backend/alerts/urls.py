from rest_framework.routers import SimpleRouter

from .views import AlertViewSet

app_name = "alerts"
router = SimpleRouter()
router.register("", AlertViewSet, basename="alert")
urlpatterns = router.urls
