"""
Single entry point for writing the audit trail. Every app calls `record_activity` instead of
creating ActivityLog rows directly, so request details are captured the same way everywhere.
"""
from __future__ import annotations

from typing import Any

from common.choices import ActivityAction, ActivitySeverity
from common.request import get_client_ip, get_user_agent

from .models import ActivityLog


def record_activity(
    action: ActivityAction | str,
    *,
    request=None,
    user=None,
    description: str = "",
    severity: ActivitySeverity | str = ActivitySeverity.INFO,
    status_code: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> ActivityLog:
    """Write one ActivityLog row. `user` defaults to the authenticated request user."""
    if user is None and request is not None and getattr(request, "user", None) is not None:
        user = request.user if request.user.is_authenticated else None
    if request is not None:
        # Tell UnauthorizedRequestMiddleware this request already has a semantic log entry.
        setattr(getattr(request, "_request", request), "_activity_logged", True)
    org_id = getattr(user, "organization_id", None) if user is not None else None
    if org_id is None and isinstance(metadata, dict) and metadata.get("organization_id"):
        org_id = metadata["organization_id"]
    return ActivityLog.objects.create(
        user=user,
        organization_id=org_id,
        action=action,
        description=description or ActivityAction(action).label,
        severity=severity,
        ip_address=get_client_ip(request) if request is not None else None,
        user_agent=get_user_agent(request) if request is not None else "",
        endpoint=(request.path[:255] if request is not None else ""),  # path only: query strings are not logged
        http_method=(request.method if request is not None else ""),
        status_code=status_code,
        metadata=metadata or {},
    )
