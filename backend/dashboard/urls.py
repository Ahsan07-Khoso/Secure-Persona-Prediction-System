from django.urls import path

from . import views

app_name = "dashboard"
urlpatterns = [
    path("summary/", views.SummaryView.as_view(), name="summary"),
    path("charts/", views.ChartsView.as_view(), name="charts"),
    path("recent-activity/", views.RecentActivityView.as_view(), name="recent-activity"),
    path("recent-alerts/", views.RecentAlertsView.as_view(), name="recent-alerts"),
]
