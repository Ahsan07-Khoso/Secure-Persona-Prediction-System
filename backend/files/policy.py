"""
File access policy: role-based plus attribute-based access control (RBAC + ABAC).
One place decides who may do what; views and the serializer only call these functions. Roles and
attributes are always read from the database-backed user object, never from the request.

Attributes
  subject:  role (ADMIN/USER), department, clearance (PUBLIC < INTERNAL < CONFIDENTIAL)
  resource: owner, sensitivity, department ("" = no department restriction)

View / download rules for a signed-in user who is neither the owner nor an admin:

| Sensitivity          | Allowed when                                                            |
|----------------------|-------------------------------------------------------------------------|
| PUBLIC               | always                                                                  |
| INTERNAL             | clearance >= INTERNAL, and same department if the file has one          |
| CONFIDENTIAL         | the file has a department, the user is in it, and clearance = CONFIDENTIAL |
| HIGHLY_CONFIDENTIAL  | never (owner and admins only)                                           |

The owner and admins can always view. Edit/delete: owner (except HIGHLY_CONFIDENTIAL) and admins.
Lowering the sensitivity of a CONFIDENTIAL or HIGHLY_CONFIDENTIAL file (declassification) is
admin-only, because it would widen who can read the data.

With the defaults (users have INTERNAL clearance, files have no department) this behaves exactly
like the original role-based policy; departments and clearance only ever *narrow* or deliberately
*share* access.
"""
from django.db.models import Q

from common.choices import Sensitivity
from common.permissions import is_admin

OPEN_LEVELS = (Sensitivity.PUBLIC, Sensitivity.INTERNAL)
RESTRICTED_LEVELS = (Sensitivity.CONFIDENTIAL, Sensitivity.HIGHLY_CONFIDENTIAL)
RANK = {Sensitivity.PUBLIC: 0, Sensitivity.INTERNAL: 1, Sensitivity.CONFIDENTIAL: 2, Sensitivity.HIGHLY_CONFIDENTIAL: 3}
CLEARANCE_RANK = {"PUBLIC": 0, "INTERNAL": 1, "CONFIDENTIAL": 2}


def _signed_in(user) -> bool:
    return bool(user and user.is_authenticated)


def is_owner(user, file) -> bool:
    return _signed_in(user) and file.owner_id == user.pk


def _clearance(user) -> int:
    return CLEARANCE_RANK.get(getattr(user, "clearance", "INTERNAL") or "INTERNAL", 1)


def _same_department(user, file) -> bool:
    file_dept = (getattr(file, "department", "") or "").strip().lower()
    user_dept = (getattr(user, "department", "") or "").strip().lower()
    return bool(file_dept) and file_dept == user_dept


def attribute_decision(user, file) -> tuple[bool, str]:
    """(allowed, reason) for a non-owner, non-admin user. The reason is shown in audit logs."""
    level = file.sensitivity
    if level == Sensitivity.PUBLIC:
        return True, "public file"
    if level == Sensitivity.INTERNAL:
        if _clearance(user) < CLEARANCE_RANK["INTERNAL"]:
            return False, "clearance below INTERNAL"
        if getattr(file, "department", "") and not _same_department(user, file):
            return False, f"file restricted to the {file.department} department"
        return True, "internal file"
    if level == Sensitivity.CONFIDENTIAL:
        if not getattr(file, "department", ""):
            return False, "confidential file not shared with a department"
        if not _same_department(user, file):
            return False, f"confidential file restricted to the {file.department} department"
        if _clearance(user) < CLEARANCE_RANK["CONFIDENTIAL"]:
            return False, "clearance below CONFIDENTIAL"
        return True, "department member with CONFIDENTIAL clearance"
    return False, "highly confidential: owner and administrators only"


def _same_org(user, file) -> bool:
    from common.tenancy import same_tenant

    return same_tenant(user, file)


def can_view(user, file) -> bool:
    if not _signed_in(user) or not _same_org(user, file):
        return False
    if is_admin(user) or is_owner(user, file):
        return True
    return attribute_decision(user, file)[0]


can_download = can_view


def can_modify(user, file) -> bool:
    if not _same_org(user, file):
        return False
    if is_admin(user):
        return True
    return is_owner(user, file) and file.sensitivity != Sensitivity.HIGHLY_CONFIDENTIAL


can_delete = can_modify


def can_change_sensitivity(user, file, new_level: str) -> bool:
    if not can_modify(user, file):
        return False
    lowering_restricted = file.sensitivity in RESTRICTED_LEVELS and RANK[new_level] < RANK[file.sensitivity]
    return is_admin(user) or not lowering_restricted


def visible_to(user, queryset):
    """Rows a user may see in lists - the same rules as can_view, expressed as one query."""
    if is_admin(user):
        return queryset
    allowed = Q(owner=user) | Q(sensitivity=Sensitivity.PUBLIC)
    clearance = _clearance(user)
    dept = (getattr(user, "department", "") or "").strip()
    if clearance >= CLEARANCE_RANK["INTERNAL"]:
        same_or_none = Q(department="") | (Q(department__iexact=dept) if dept else Q(pk__in=[]))
        allowed |= Q(sensitivity=Sensitivity.INTERNAL) & same_or_none
    if clearance >= CLEARANCE_RANK["CONFIDENTIAL"] and dept:
        allowed |= Q(sensitivity=Sensitivity.CONFIDENTIAL, department__iexact=dept) & ~Q(department="")
    return queryset.filter(allowed)


# ----------------------------------------------------------------------------- sharing (send to a user)
def can_share(user, file) -> bool:
    """Owners share their own files (not highly confidential ones); administrators may share any file."""
    if not _signed_in(user) or not _same_org(user, file):
        return False
    if is_admin(user):
        return True
    return is_owner(user, file) and file.sensitivity != Sensitivity.HIGHLY_CONFIDENTIAL


SHARE_CLEARANCE = {Sensitivity.PUBLIC: 0, Sensitivity.INTERNAL: 1, Sensitivity.CONFIDENTIAL: 2,
                   Sensitivity.HIGHLY_CONFIDENTIAL: 2}


def share_decision(sender, recipient, file) -> tuple[bool, str]:
    """
    May `sender` give `recipient` this file? Re-checked at every download with the recipient's
    current attributes, so a later clearance or department change takes effect immediately.

      * same organisation, active account, not yourself;
      * recipient clearance >= the file's level (PUBLIC 0, INTERNAL 1, CONFIDENTIAL 2);
      * a department-restricted file goes only to that department (administrators may override);
      * highly confidential: only an administrator may share it, and only with CONFIDENTIAL clearance.
    """
    from common.tenancy import org_id_of

    if recipient is None or not recipient.is_active:
        return False, "the recipient's account is not active"
    if recipient.pk == sender.pk:
        return False, "you can't share a file with yourself"
    if org_id_of(recipient) != getattr(file, "organization_id", None):
        return False, "the recipient is outside the file's organisation"
    if file.sensitivity == Sensitivity.HIGHLY_CONFIDENTIAL and not is_admin(sender):
        return False, "only administrators can share highly confidential files"
    needed = SHARE_CLEARANCE[file.sensitivity]
    if _clearance(recipient) < needed and not is_admin(recipient):
        return False, f"the recipient's clearance is below {file.get_sensitivity_display().upper()}"
    if getattr(file, "department", "") and not _same_department(recipient, file) and not is_admin(sender) \
            and not is_admin(recipient):
        return False, f"the file is restricted to the {file.department} department"
    return True, "allowed"
