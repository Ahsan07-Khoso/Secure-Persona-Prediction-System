from django.urls import path

from .views import MyRecommendationsView

app_name = "recommendations"
urlpatterns = [path("", MyRecommendationsView.as_view(), name="mine")]
