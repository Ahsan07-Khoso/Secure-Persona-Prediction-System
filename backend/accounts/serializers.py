import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from common.choices import Gender

from .models import Clearance, Role

User = get_user_model()
PHONE_RE = re.compile(r"^\+?[0-9][0-9\s-]{6,19}$")


class UserSerializer(serializers.ModelSerializer):
    """Read-only public representation. Never includes the password hash or tokens."""

    created_at = serializers.DateTimeField(source="date_joined", read_only=True)
    is_locked = serializers.BooleanField(read_only=True)
    has_password = serializers.SerializerMethodField()
    social_providers = serializers.SerializerMethodField()
    organization = serializers.SerializerMethodField()
    is_platform_admin = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "phone", "age", "gender", "role",
                  "is_active", "is_locked", "created_at", "updated_at", "last_login",
                  "email_verified", "department", "clearance", "mfa_enabled", "email_alerts",
                  "has_password", "social_providers", "organization", "is_platform_admin"]
        read_only_fields = fields

    def get_has_password(self, obj) -> bool:
        return obj.has_usable_password()  # False for accounts created through Google/Facebook/GitHub

    def get_social_providers(self, obj) -> list[str]:
        return sorted({s.provider for s in obj.social_accounts.all()})

    def get_organization(self, obj):
        org = obj.organization if obj.organization_id else None
        if org is None:
            return None
        return {"id": org.pk, "name": org.name, "slug": org.slug, "primary_color": org.primary_color,
                "require_mfa": org.require_mfa}

    def get_is_platform_admin(self, obj) -> bool:
        from common.tenancy import is_platform_admin

        return is_platform_admin(obj)


def _validate_phone(value: str) -> str:
    value = (value or "").strip()
    if value and not PHONE_RE.match(value):
        raise serializers.ValidationError("Enter a valid phone number, e.g. +92 300 1234567.")
    return value


class RegisterSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    username = serializers.RegexField(r"^[\w.@+-]{3,150}$", max_length=150,
                                      error_messages={"invalid": "Use 3–150 letters, numbers or . @ + - _"})
    email = serializers.EmailField(max_length=254)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    age = serializers.IntegerField(min_value=13, max_value=120)
    gender = serializers.ChoiceField(choices=Gender.choices)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    # Company invite code, or the token from a personal invitation link (organizations/services.py).
    invite = serializers.CharField(required=False, allow_blank=True, max_length=64, default="", write_only=True)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_phone(self, value):
        return _validate_phone(value)

    def validate(self, attrs):
        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "The passwords don't match."})
        # Run Django's validators, including "too similar to your username/email".
        candidate = User(username=attrs["username"], email=attrs["email"],
                         first_name=attrs["first_name"], last_name=attrs["last_name"])
        try:
            validate_password(attrs["password"], user=candidate)
        except Exception as exc:  # django.core.exceptions.ValidationError
            raise serializers.ValidationError({"password": list(getattr(exc, "messages", [str(exc)]))})
        attrs["membership"] = self._membership(attrs)
        return attrs

    def _membership(self, attrs):
        from organizations.services import resolve_membership

        return resolve_membership(attrs["email"], attrs.get("invite", ""))

    def create(self, validated):
        from django.conf import settings

        from organizations.services import accept

        validated.pop("confirm_password")
        validated.pop("invite", None)
        membership = validated.pop("membership")
        password = validated.pop("password")
        org = membership.organization
        # The role is never taken from input: it is USER, or what a personal invitation granted.
        # A personal invitation was emailed to this address, so opening it proves the address.
        verified = not settings.REQUIRE_EMAIL_VERIFICATION or membership.via == "invitation"
        user = User.objects.create_user(password=password, role=membership.role, organization=org,
                                        clearance=org.default_clearance if org else Clearance.INTERNAL,
                                        email_verified=verified, **validated)
        accept(membership)
        return user


class CompanySignupSerializer(RegisterSerializer):
    """A new company and its first administrator."""

    organization_name = serializers.CharField(max_length=120, min_length=2)

    def _membership(self, attrs):
        return None  # the company is created, not joined

    def create(self, validated):
        from organizations.services import create_organization

        name = validated.pop("organization_name")
        for key in ("confirm_password", "invite", "membership"):
            validated.pop(key, None)
        password = validated.pop("password")
        return create_organization(name=name, owner_data=validated, password=password)


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(trim_whitespace=False, max_length=128)


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone", "age", "gender"]
        extra_kwargs = {
            "first_name": {"required": True, "allow_blank": False},
            "last_name": {"required": True, "allow_blank": False},
            "email": {"required": True},
            "age": {"min_value": 13, "max_value": 120},
        }

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_phone(self, value):
        return _validate_phone(value)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False, max_length=128)
    new_password = serializers.CharField(trim_whitespace=False, max_length=128)
    confirm_password = serializers.CharField(trim_whitespace=False, max_length=128)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["old_password"]):
            raise serializers.ValidationError({"old_password": "Your current password is incorrect."})
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "The passwords don't match."})
        if attrs["new_password"] == attrs["old_password"]:
            raise serializers.ValidationError({"new_password": "Choose a password different from the current one."})
        try:
            validate_password(attrs["new_password"], user=user)
        except Exception as exc:
            raise serializers.ValidationError({"new_password": list(getattr(exc, "messages", [str(exc)]))})
        return attrs


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    """The only fields an administrator can change on an account: role, status and access attributes."""

    department = serializers.RegexField(r"^[\w &.-]{0,60}$", required=False, allow_blank=True,
                                        error_messages={"invalid": "Use letters, numbers, spaces and & . - only."})
    clearance = serializers.ChoiceField(choices=Clearance.choices, required=False)

    class Meta:
        model = User
        fields = ["role", "is_active", "department", "clearance"]

    def validate(self, attrs):
        request = self.context["request"]
        if self.instance and self.instance.pk == request.user.pk and ({"role", "is_active"} & set(attrs)):
            raise serializers.ValidationError("You can't change your own role or status.")
        if self.instance and self.instance.is_superuser and not request.user.is_superuser:
            raise serializers.ValidationError("Platform operator accounts can't be changed here.")
        if "department" in attrs:
            attrs["department"] = attrs["department"].strip()
        return attrs


# ----------------------------------------------------------------------------- new flows
class EmailOnlySerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=600)


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=100)
    new_password = serializers.CharField(trim_whitespace=False, max_length=128)
    confirm_password = serializers.CharField(trim_whitespace=False, max_length=128)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "The passwords don't match."})
        return attrs


class MfaCodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=20)


class MfaVerifySerializer(serializers.Serializer):
    ticket = serializers.CharField(max_length=600)
    code = serializers.CharField(max_length=20)


class MfaDisableSerializer(serializers.Serializer):
    password = serializers.CharField(trim_whitespace=False, max_length=128, required=False, allow_blank=True)
    code = serializers.CharField(max_length=20)


class PreferencesSerializer(serializers.Serializer):
    email_alerts = serializers.BooleanField()


class SessionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    method = serializers.CharField()
    ip_address = serializers.CharField(allow_null=True)
    user_agent = serializers.CharField()
    created_at = serializers.DateTimeField()
    last_seen_at = serializers.DateTimeField()
    is_current = serializers.BooleanField()
