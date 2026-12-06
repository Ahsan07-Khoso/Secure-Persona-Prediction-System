"""
Multi-tenancy (one deployment, many organisations).

Every organisation-owned row (users, activity, alerts, security events, files, shares, predictions,
emails, rule overrides) stores `organization_id` directly. All isolation goes through these helpers,
so the rule lives in one place:

* A **platform operator** (a Django superuser who belongs to no organisation) sees every tenant.
* Everyone else sees only rows of **their own organisation**. Rows with no organisation form their
  own pool (legacy data, single-company installs), so a user without an organisation still sees
  only organisation-less rows - never another company's.

Organisation ADMINs are therefore "tenant administrators": full power inside their company and no
visibility outside it.
"""
from __future__ import annotations


def is_platform_admin(user) -> bool:
    return bool(user and getattr(user, "is_authenticated", False) and user.is_superuser
                and getattr(user, "organization_id", None) is None)


def org_id_of(user):
    return getattr(user, "organization_id", None) if user is not None and getattr(user, "is_authenticated", True) else None


def tenant_filter(queryset, user, field: str = "organization"):
    """Restrict a queryset to the user's organisation (platform operators see everything)."""
    if is_platform_admin(user):
        return queryset
    org_id = org_id_of(user)
    if org_id is None:
        return queryset.filter(**{f"{field}__isnull": True})
    return queryset.filter(**{f"{field}_id" if "__" not in field else field: org_id})


def same_tenant(user, obj, field: str = "organization_id") -> bool:
    """Object-level check: may this user's organisation see `obj`?"""
    if is_platform_admin(user):
        return True
    return getattr(obj, field, None) == org_id_of(user)
