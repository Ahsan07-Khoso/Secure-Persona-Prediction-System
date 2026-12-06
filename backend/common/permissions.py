"""
Authorization building blocks. The role is always read from the database-backed request.user,
never from request data or headers.
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission


def is_admin(user) -> bool:
    return bool(user and user.is_authenticated and getattr(user, "role", None) == "ADMIN")


class IsAdmin(BasePermission):
    message = "This action is only available to administrators."

    def has_permission(self, request, view):
        return is_admin(request.user)


class IsAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS and request.user.is_authenticated or is_admin(request.user)


class IsOwnerOrAdmin(BasePermission):
    """
    Object-level check. `owner_field` on the view names the attribute holding the owner
    (default "user"). List endpoints must ALSO filter their queryset by owner; this class only
    guards single-object access.
    """

    def has_object_permission(self, request, view, obj):
        from common.tenancy import same_tenant

        if is_admin(request.user):
            return same_tenant(request.user, obj) if hasattr(obj, "organization_id") else True
        owner = getattr(obj, getattr(view, "owner_field", "user"), None)
        return owner is not None and owner == request.user


class OwnedQuerysetMixin:
    """Users see their own rows; administrators see every row of their organisation (common/tenancy.py)."""

    owner_field = "user"

    def get_queryset(self):
        from common.tenancy import tenant_filter

        queryset = super().get_queryset()
        if is_admin(self.request.user):
            return tenant_filter(queryset, self.request.user)  # admins see their whole organisation
        return queryset.filter(**{self.owner_field: self.request.user})


def is_platform_admin(user) -> bool:
    from common.tenancy import is_platform_admin as _check

    return _check(user)


class IsPlatformAdmin(BasePermission):
    """Platform operators: superusers who belong to no organisation (they run the service)."""

    message = "This action is only available to platform operators."

    def has_permission(self, request, view):
        return is_platform_admin(request.user)


class IsGlobalAdmin(BasePermission):
    """
    Administrators of shared, platform-wide resources (the persona ML model, its labels): platform
    operators, or the admins of a single-company install (admins who belong to no organisation).
    A company's admins can view these but not change them, since a change would affect every company.
    """

    message = "Only the platform operator can change the shared persona model."

    def has_permission(self, request, view):
        user = request.user
        return is_admin(user) and getattr(user, "organization_id", None) is None
