"""
Organisation lifecycle: company sign-up, joining (invite code, personal invitation, company email
domain), invitations, and seat limits. Views stay thin and call these functions.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from .models import Invitation, Organization, new_invite_code

# Public mail providers can never be a company's auto-join domain (anyone can get such an address).
PUBLIC_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "icloud.com",
    "me.com", "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "yandex.com", "zoho.com",
}


@dataclass
class Membership:
    organization: Organization | None
    role: str = "USER"
    invitation: Invitation | None = None
    via: str = ""  # "invitation", "invite_code", "domain" or "" (no organisation)


def unique_slug(name: str) -> str:
    base = slugify(name)[:50] or "company"
    slug, n = base, 2
    while Organization.objects.filter(slug=slug).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


def clean_domains(domains) -> list[str]:
    out = []
    for d in domains or []:
        d = str(d).strip().lower().lstrip("@")
        if not d:
            continue
        if "." not in d or " " in d or len(d) > 100:
            raise ValidationError(f"'{d}' is not a valid domain.")
        if d in PUBLIC_EMAIL_DOMAINS:
            raise ValidationError(f"'{d}' is a public email provider and can't be a company domain.")
        if d not in out:
            out.append(d)
    return out[:20]


def check_seat(org: Organization | None) -> None:
    if org is None:
        return
    if not org.is_active:
        raise ValidationError({"invite": ["This organisation is suspended. Contact its administrator."]})
    if org.seats_left() == 0:
        raise ValidationError({"invite": [f"{org.name} has reached its user limit. Ask its administrator to add seats."]})


def resolve_membership(email: str, invite: str = "") -> Membership:
    """
    Which organisation a new account joins, in order of precedence:
      1. a personal invitation token (must match the email; may grant ADMIN),
      2. the organisation's shared invite code,
      3. a company email domain the organisation has enabled for self sign-up.
    """
    invite = (invite or "").strip()
    email = (email or "").strip().lower()
    if invite:
        inv = Invitation.objects.select_related("organization").filter(token=invite).first()
        if inv is not None:
            if not inv.is_usable:
                raise ValidationError({"invite": ["This invitation has expired or was already used."]})
            if inv.email.lower() != email:
                raise ValidationError({"invite": ["This invitation was sent to a different email address."]})
            check_seat(inv.organization)
            return Membership(inv.organization, inv.role, inv, "invitation")
        org = Organization.objects.filter(invite_code=invite).first()
        if org is None:
            raise ValidationError({"invite": ["This invite code is not valid."]})
        check_seat(org)
        return Membership(org, "USER", None, "invite_code")
    domain = email.rsplit("@", 1)[-1]
    if domain and domain not in PUBLIC_EMAIL_DOMAINS:
        for org in Organization.objects.filter(allow_domain_signup=True, status=Organization.Status.ACTIVE):
            if org.domain_allowed(email):
                check_seat(org)
                return Membership(org, "USER", None, "domain")
    if getattr(settings, "SIGNUP_REQUIRES_ORGANIZATION", True):
        raise ValidationError({"invite": ["Your email isn't linked to a company on this system. Use the invite link or code "
                                          "from your company administrator, or register your company."]})
    return Membership(None)


def accept(membership: Membership) -> None:
    if membership.invitation is not None:
        Invitation.objects.filter(pk=membership.invitation.pk).update(accepted_at=timezone.now())


@transaction.atomic
def create_organization(*, name: str, owner_data: dict, password: str) -> tuple[Organization, object]:
    """Self-service company sign-up: creates the organisation and its first administrator."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    org = Organization.objects.create(name=name.strip()[:120], slug=unique_slug(name))
    owner = User.objects.create_user(password=password, role="ADMIN", organization=org, clearance="CONFIDENTIAL",
                                     email_verified=not settings.REQUIRE_EMAIL_VERIFICATION, **owner_data)
    org.created_by = owner
    org.save(update_fields=["created_by"])
    return org, owner


def rotate_invite_code(org: Organization) -> str:
    org.invite_code = new_invite_code()
    org.save(update_fields=["invite_code", "updated_at"])
    return org.invite_code


def create_invitation(org: Organization, *, email: str, role: str, invited_by) -> Invitation:
    email = email.strip().lower()
    from django.contrib.auth import get_user_model

    if get_user_model().objects.filter(email__iexact=email).exists():
        raise ValidationError({"email": ["Someone with this email already has an account."]})
    check_seat(org)
    Invitation.objects.filter(organization=org, email=email, accepted_at__isnull=True, revoked_at__isnull=True).update(
        revoked_at=timezone.now())  # one live invitation per address
    return Invitation.objects.create(
        organization=org, email=email, role=role if role in ("USER", "ADMIN") else "USER",
        token=secrets.token_urlsafe(32), invited_by=invited_by,
        expires_at=timezone.now() + timedelta(days=getattr(settings, "INVITATION_DAYS", 7)),
    )


def invite_link(token_or_code: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/register?invite={token_or_code}"
