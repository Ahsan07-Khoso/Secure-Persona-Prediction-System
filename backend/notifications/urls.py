from rest_framework.routers import SimpleRouter

from .views import EmailLogViewSet

app_name = "notifications"
router = SimpleRouter()
router.register("emails", EmailLogViewSet, basename="email")
urlpatterns = router.urls
