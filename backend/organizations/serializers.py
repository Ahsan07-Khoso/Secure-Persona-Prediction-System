import base64
import re

from rest_framework import serializers

from .models import Invitation, Organization
from .services import clean_domains

LOGO_RE = re.compile(r"^data:image/(png|jpeg);base64,([A-Za-z0-9+/=]+)$")
LOGO_MAX_BYTES = 150 * 1024
MAGIC = {"png": b"\x89PNG\r\n\x1a\n", "jpeg": b"\xff\xd8\xff"}


def validate_logo(value: str) -> str:
    """Only PNG/JPEG data URIs whose bytes really are PNG/JPEG (no SVG: it can carry scripts)."""
    if not value:
        return ""
    m = LOGO_RE.match(value.strip())
    if not m:
        raise serializers.ValidationError("Upload a PNG or JPEG image.")
    try:
        raw = base64.b64decode(m.group(2), validate=True)
    except ValueError:
        raise serializers.ValidationError("The image data is corrupted.") from None
    if len(raw) > LOGO_MAX_BYTES:
        raise serializers.ValidationError("The logo must be at most 150 KB.")
    if not raw.startswith(MAGIC[m.group(1)]):
        raise serializers.ValidationError("The file content doesn't match its image type.")
    return value.strip()


class OrganizationBrandSerializer(serializers.ModelSerializer):
    """What every member (and the invite page) may see."""

    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "primary_color", "logo", "require_mfa"]
        read_only_fields = fields


class OrganizationSerializer(serializers.ModelSerializer):
    """Full settings, for the organisation's administrators."""

    member_count = serializers.SerializerMethodField()
    seats_left = serializers.SerializerMethodField()
    invite_link = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "status", "plan", "max_users", "member_count", "seats_left",
                  "primary_color", "logo", "invite_code", "invite_link", "allowed_email_domains", "allow_domain_signup",
                  "require_mfa", "default_clearance", "log_retention_days", "created_at"]
        read_only_fields = fields

    def get_member_count(self, obj) -> int:
        return obj.members.filter(is_active=True).count()

    def get_seats_left(self, obj):
        return obj.seats_left()

    def get_invite_link(self, obj) -> str:
        from .services import invite_link

        return invite_link(obj.invite_code)


class OrganizationUpdateSerializer(serializers.ModelSerializer):
    logo = serializers.CharField(required=False, allow_blank=True, max_length=220_000)
    default_clearance = serializers.ChoiceField(choices=["PUBLIC", "INTERNAL", "CONFIDENTIAL"], required=False)
    log_retention_days = serializers.IntegerField(min_value=30, max_value=3650, required=False)
    allowed_email_domains = serializers.ListField(child=serializers.CharField(max_length=100), required=False,
                                                  max_length=20)

    class Meta:
        model = Organization
        fields = ["name", "primary_color", "logo", "allowed_email_domains", "allow_domain_signup", "require_mfa",
                  "default_clearance", "log_retention_days"]

    def validate_logo(self, value):
        return validate_logo(value)

    def validate_allowed_email_domains(self, value):
        return clean_domains(value)


class PlatformOrganizationSerializer(OrganizationSerializer):
    """Platform operators additionally manage status, plan and seat limits."""

    class Meta(OrganizationSerializer.Meta):
        read_only_fields = [f for f in OrganizationSerializer.Meta.fields if f not in ("status", "plan", "max_users")]


class InvitationSerializer(serializers.ModelSerializer):
    invited_by = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "invited_by", "created_at", "expires_at", "accepted_at", "status"]
        read_only_fields = fields

    def get_invited_by(self, obj):
        return obj.invited_by.username if obj.invited_by_id else None

    def get_status(self, obj) -> str:
        if obj.accepted_at:
            return "ACCEPTED"
        if obj.revoked_at:
            return "REVOKED"
        return "PENDING" if obj.is_usable else "EXPIRED"


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=["USER", "ADMIN"], default="USER")
