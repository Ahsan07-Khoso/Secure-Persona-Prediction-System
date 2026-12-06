"""User management for administrators (/api/users/). Normal users get 403 on every route."""
from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action

from activity.services import record_activity
from common.choices import ActivityAction
from common.permissions import IsAdmin
from common.responses import ok
from common.tenancy import tenant_filter

from .serializers import AdminUserUpdateSerializer, UserSerializer
from .tokens import revoke_all_refresh_tokens

User = get_user_model()


@extend_schema_view(
    list=extend_schema(tags=["users"], summary="List users"),
    retrieve=extend_schema(tags=["users"], summary="User detail"),
    partial_update=extend_schema(tags=["users"], summary="Change role, status, department or clearance",
                                 request=AdminUserUpdateSerializer, responses={200: UserSerializer}),
)
class UserAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdmin]
    serializer_class = UserSerializer
    queryset = User.objects.all().prefetch_related("social_accounts").order_by("-date_joined")

    def get_queryset(self):
        # Administrators manage the people in their own organisation only.
        return tenant_filter(super().get_queryset(), self.request.user)
    filterset_fields = ["role", "is_active", "department", "clearance", "mfa_enabled", "email_verified"]
    search_fields = ["username", "email", "first_name", "last_name", "department"]
    ordering_fields = ["date_joined", "last_login", "username"]
    http_method_names = ["get", "patch", "post", "head", "options"]  # no PUT, no DELETE: deactivate instead

    def partial_update(self, request, *args, **kwargs):
        target = self.get_object()
        serializer = AdminUserUpdateSerializer(target, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        changes = {k: v for k, v in serializer.validated_data.items() if getattr(target, k) != v}
        user = serializer.save()
        if changes.get("is_active") is False:
            revoke_all_refresh_tokens(user)  # a deactivated user loses every session immediately
        # Department/clearance changes need no session handling: every file request is evaluated
        # against the current attributes (files/policy.py), so they take effect immediately.
        if changes:
            record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                            description=f"Changed {', '.join(sorted(changes))} of {user.username}",
                            metadata={"target_user_id": user.pk, "changes": changes})
        return ok(UserSerializer(user).data, "User updated.")

    @extend_schema(tags=["users"], summary="Unlock an account locked by failed sign-ins", request=None,
                   responses={200: UserSerializer})
    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        user = self.get_object()
        user.locked_until = None
        user.save(update_fields=["locked_until", "updated_at"])
        record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                        description=f"Unlocked {user.username}", metadata={"target_user_id": user.pk})
        return ok(UserSerializer(user).data, "Account unlocked.")

    @extend_schema(tags=["users"], summary="Sign a user out of every device", request=None, responses={200: UserSerializer})
    @action(detail=True, methods=["post"], url_path="revoke-sessions")
    def revoke_sessions(self, request, pk=None):
        user = self.get_object()
        revoked = revoke_all_refresh_tokens(user)
        record_activity(ActivityAction.SESSION_REVOKED, request=request, status_code=200,
                        description=f"Signed {user.username} out of every device",
                        metadata={"target_user_id": user.pk, "tokens_revoked": revoked})
        return ok(UserSerializer(user).data, f"{user.username} has been signed out everywhere.")

    @extend_schema(tags=["users"], summary="Turn off a user's 2FA (lost phone)", request=None, responses={200: UserSerializer})
    @action(detail=True, methods=["post"], url_path="reset-mfa")
    def reset_mfa(self, request, pk=None):
        from . import mfa

        user = self.get_object()
        mfa.disable(user)
        record_activity(ActivityAction.MFA_CHANGE, request=request, status_code=200,
                        description=f"Administrator turned off 2FA for {user.username}", metadata={"target_user_id": user.pk})
        return ok(UserSerializer(user).data, f"Two-factor authentication turned off for {user.username}.")
