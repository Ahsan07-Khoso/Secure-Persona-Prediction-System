from rest_framework.routers import SimpleRouter

from .views import ColleaguesView, FileShareViewSet, FileViewSet

app_name = "files"
shares = SimpleRouter()
shares.register("shares", FileShareViewSet, basename="share")
shares.register("colleagues", ColleaguesView, basename="colleague")
router = SimpleRouter()
router.register("", FileViewSet, basename="file")
# The share routes come first: the file router's detail pattern would otherwise read "shares" as a file id.
urlpatterns = shares.urls + router.urls
