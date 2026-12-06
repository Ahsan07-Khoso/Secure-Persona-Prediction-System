from django.urls import path

from . import views

app_name = "personas"
urlpatterns = [
    path("labels/", views.ActiveLabelsView.as_view(), name="active-labels"),
    path("labels/<int:pk>/", views.PersonaLabelView.as_view(), name="label-detail"),
    path("me/", views.MyPersonaView.as_view(), name="me"),
    path("reveal/", views.PersonaRevealView.as_view(), name="reveal"),
    path("models/", views.ModelListView.as_view(), name="model-list"),
    path("models/<int:pk>/activate/", views.ActivateModelView.as_view(), name="model-activate"),
    path("models/<int:pk>/comparison/", views.ModelComparisonView.as_view(), name="model-comparison"),
    path("models/<int:pk>/plots/<str:name>/", views.ModelPlotView.as_view(), name="model-plot"),
]
