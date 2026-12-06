"""User administration routes, mounted at /api/users/."""
from rest_framework.routers import SimpleRouter

from .admin_views import UserAdminViewSet

app_name = "users"
router = SimpleRouter()
router.register("", UserAdminViewSet, basename="user")
urlpatterns = router.urls
