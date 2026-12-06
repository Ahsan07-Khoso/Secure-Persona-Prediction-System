"""
/api/organizations/ - company sign-up, invitations, the current organisation's settings, and
platform-operator management of every organisation.
"""
from django.conf import settings
from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from activity.services import record_activity
from common.choices import ActivityAction
from common.permissions import IsAdmin, IsPlatformAdmin, is_admin
from common.responses import created, ok

from . import services
from .models import Invitation, Organization
from .serializers import (
    InvitationCreateSerializer, InvitationSerializer, OrganizationBrandSerializer, OrganizationSerializer,
    OrganizationUpdateSerializer, PlatformOrganizationSerializer,
)

TAG = ["organizations"]


def _current_org(request) -> Organization:
    org = getattr(request.user, "organization", None)
    if org is None:
        raise NotFound("Your account doesn't belong to an organisation.")
    return org


class CompanySignupView(APIView):
    """Register a new company and its first administrator (self-service onboarding)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "org_signup"

    @extend_schema(tags=TAG, summary="Register a company (creates its first administrator)", responses={201: None})
    def post(self, request):
        from accounts.serializers import CompanySignupSerializer, UserSerializer
        from notifications import services as mail

        if not getattr(settings, "ALLOW_ORGANIZATION_SIGNUP", True):
            raise PermissionDenied("New companies are created by the platform operator. Contact support.")
        serializer = CompanySignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org, owner = serializer.save()
        record_activity(ActivityAction.REGISTER, request=request, user=owner, status_code=201,
                        description=f"Company '{org.name}' registered by {owner.username}",
                        metadata={"organization_id": org.pk})
        if not owner.email_verified:
            mail.send_verification_email(owner)
        return created({"organization": OrganizationBrandSerializer(org).data, "user": UserSerializer(owner).data},
                       f"{org.name} is registered. Check your inbox to verify your email address.")


class InviteLookupView(APIView):
    """Shows the company name/branding on the sign-up page for an invite link. Reveals nothing else."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invite_lookup"

    @extend_schema(tags=TAG, summary="Look up an invite code or invitation link", responses={200: None})
    def get(self, request):
        code = (request.query_params.get("invite") or "").strip()
        if not code:
            raise NotFound("Invite not found.")
        inv = Invitation.objects.select_related("organization").filter(token=code).first()
        if inv is not None:
            if not inv.is_usable or not inv.organization.is_active:
                raise NotFound("This invitation has expired or was already used.")
            return ok({"organization": OrganizationBrandSerializer(inv.organization).data,
                       "email": inv.email, "role": inv.role, "personal": True})
        org = Organization.objects.filter(invite_code=code, status=Organization.Status.ACTIVE).first()
        if org is None:
            raise NotFound("This invite code is not valid.")
        return ok({"organization": OrganizationBrandSerializer(org).data, "email": "", "role": "USER", "personal": False})


class CurrentOrganizationView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=TAG, summary="My organisation (admins get full settings)", responses={200: OrganizationSerializer})
    def get(self, request):
        org = _current_org(request)
        data = OrganizationSerializer(org).data if is_admin(request.user) else OrganizationBrandSerializer(org).data
        return ok(data)

    @extend_schema(tags=TAG, summary="Update organisation settings (admin)", request=OrganizationUpdateSerializer,
                   responses={200: OrganizationSerializer})
    def patch(self, request):
        if not is_admin(request.user):
            raise PermissionDenied("Only administrators can change organisation settings.")
        org = _current_org(request)
        serializer = OrganizationUpdateSerializer(org, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        changes = sorted(k for k, v in serializer.validated_data.items() if getattr(org, k) != v)
        org = serializer.save()
        if changes:
            record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                            description=f"Organisation settings changed: {', '.join(changes)}",
                            metadata={"organization_id": org.pk, "fields": changes})
        return ok(OrganizationSerializer(org).data, "Organisation settings saved.")


class RotateInviteCodeView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="Replace the shared invite code (old links stop working)", request=None,
                   responses={200: OrganizationSerializer})
    def post(self, request):
        org = _current_org(request)
        services.rotate_invite_code(org)
        record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                        description="Organisation invite code replaced", metadata={"organization_id": org.pk})
        return ok(OrganizationSerializer(org).data, "New invite code created. The old one no longer works.")


class InvitationListView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="Invitations sent", responses={200: InvitationSerializer(many=True)})
    def get(self, request):
        org = _current_org(request)
        return ok(InvitationSerializer(org.invitations.select_related("invited_by")[:200], many=True).data)

    @extend_schema(tags=TAG, summary="Invite someone by email", request=InvitationCreateSerializer,
                   responses={201: InvitationSerializer})
    def post(self, request):
        from notifications import services as mail

        org = _current_org(request)
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        inv = services.create_invitation(org, invited_by=request.user, **serializer.validated_data)
        mail.send_invitation_email(inv)
        record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=201,
                        description=f"Invited {inv.email} as {inv.role}",
                        metadata={"invitation_id": inv.pk, "email": inv.email, "role": inv.role})
        return created(InvitationSerializer(inv).data, f"Invitation sent to {inv.email}.")


class InvitationRevokeView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=TAG, summary="Cancel an invitation", responses={200: InvitationSerializer})
    def delete(self, request, pk: int):
        from django.utils import timezone

        org = _current_org(request)
        inv = org.invitations.filter(pk=pk).first()
        if inv is None:
            raise NotFound()
        if inv.accepted_at is None and inv.revoked_at is None:
            inv.revoked_at = timezone.now()
            inv.save(update_fields=["revoked_at"])
            record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                            description=f"Cancelled the invitation for {inv.email}", metadata={"invitation_id": inv.pk})
        return ok(InvitationSerializer(inv).data, "Invitation cancelled.")


class PlatformOrganizationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                                  viewsets.GenericViewSet):
    """Platform operators see every company, its usage, and can suspend it or change its plan."""

    permission_classes = [IsPlatformAdmin]
    serializer_class = PlatformOrganizationSerializer
    search_fields = ["name", "slug"]
    filterset_fields = ["status", "plan"]
    ordering_fields = ["name", "created_at"]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return Organization.objects.annotate(
            active_members=Count("members", filter=Q(members__is_active=True)),
        ).order_by("name")

    def partial_update(self, request, *args, **kwargs):
        org = self.get_object()
        serializer = PlatformOrganizationSerializer(org, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        before = {k: getattr(org, k) for k in serializer.validated_data}
        org = serializer.save()
        if org.status == Organization.Status.SUSPENDED and before.get("status") != org.status:
            from accounts.tokens import revoke_all_refresh_tokens

            for member in org.members.all():  # suspension signs everyone out immediately
                revoke_all_refresh_tokens(member)
        record_activity(ActivityAction.USER_MANAGEMENT, request=request, status_code=200,
                        description=f"Platform: organisation '{org.name}' updated ({', '.join(sorted(before))})",
                        metadata={"organization_id": org.pk, "before": before,
                                  "after": {k: getattr(org, k) for k in before}})
        return ok(PlatformOrganizationSerializer(org).data, "Organisation updated.")


class PlatformSummaryView(APIView):
    permission_classes = [IsPlatformAdmin]

    @extend_schema(tags=TAG, summary="Platform usage summary", responses={200: serializers.DictField()})
    def get(self, request):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        return ok({
            "organizations": Organization.objects.count(),
            "active_organizations": Organization.objects.filter(status=Organization.Status.ACTIVE).count(),
            "users": User.objects.filter(is_active=True).count(),
            "users_without_organization": User.objects.filter(is_active=True, organization__isnull=True).count(),
        })
