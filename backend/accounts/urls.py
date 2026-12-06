"""Authentication routes, mounted at /api/auth/."""
from django.urls import path

from . import social_views, views

app_name = "accounts"
urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("verify-email/", views.VerifyEmailView.as_view(), name="verify-email"),
    path("resend-verification/", views.ResendVerificationView.as_view(), name="resend-verification"),
    path("password-reset/", views.PasswordResetRequestView.as_view(), name="password-reset"),
    path("password-reset/confirm/", views.PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("mfa/verify/", views.MfaVerifyView.as_view(), name="mfa-verify"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("token/refresh/", views.TokenRefreshView.as_view(), name="token-refresh"),
    path("me/", views.MeView.as_view(), name="me"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("preferences/", views.PreferencesView.as_view(), name="preferences"),
    path("change-password/", views.ChangePasswordView.as_view(), name="change-password"),
    path("mfa/setup/", views.MfaSetupView.as_view(), name="mfa-setup"),
    path("mfa/enable/", views.MfaEnableView.as_view(), name="mfa-enable"),
    path("mfa/disable/", views.MfaDisableView.as_view(), name="mfa-disable"),
    path("sessions/", views.SessionListView.as_view(), name="sessions"),
    path("sessions/<int:pk>/", views.SessionDetailView.as_view(), name="session-detail"),
    path("social/providers/", social_views.SocialProvidersView.as_view(), name="social-providers"),
    path("social/<str:provider>/start/", social_views.SocialStartView.as_view(), name="social-start"),
    path("social/<str:provider>/callback/", social_views.SocialCallbackView.as_view(), name="social-callback"),
]
