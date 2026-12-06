"""Organisation routes, mounted at /api/organizations/."""
from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

app_name = "organizations"
router = SimpleRouter()
router.register("platform", views.PlatformOrganizationViewSet, basename="platform-org")

urlpatterns = [
    path("signup/", views.CompanySignupView.as_view(), name="signup"),
    path("lookup/", views.InviteLookupView.as_view(), name="lookup"),
    path("current/", views.CurrentOrganizationView.as_view(), name="current"),
    path("current/invite-code/", views.RotateInviteCodeView.as_view(), name="rotate-invite"),
    path("current/invitations/", views.InvitationListView.as_view(), name="invitations"),
    path("current/invitations/<int:pk>/", views.InvitationRevokeView.as_view(), name="invitation-revoke"),
    path("platform-summary/", views.PlatformSummaryView.as_view(), name="platform-summary"),
    *router.urls,
]
