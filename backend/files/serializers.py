from rest_framework import serializers

from common.choices import Sensitivity

from . import policy
from .models import ProtectedFile


class ProtectedFileSerializer(serializers.ModelSerializer):
    """storage_path and secure_filename are internal and never serialised."""

    owner = serializers.SerializerMethodField()
    can_download = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    encrypted = serializers.SerializerMethodField()

    class Meta:
        model = ProtectedFile
        fields = ["id", "original_filename", "mime_type", "extension", "size_bytes", "sha256", "sensitivity",
                  "security_status", "owner", "description", "department", "encrypted", "uploaded_at",
                  "can_download", "can_delete", "can_edit"]
        read_only_fields = fields

    def _user(self):
        return self.context["request"].user

    def get_owner(self, obj):
        return {"id": obj.owner_id, "username": obj.owner.username}

    def get_can_download(self, obj):
        return policy.can_download(self._user(), obj) and obj.security_status != "QUARANTINED"

    def get_can_delete(self, obj):
        return policy.can_delete(self._user(), obj)

    def get_can_edit(self, obj):
        return policy.can_modify(self._user(), obj)

    def get_encrypted(self, obj) -> bool:
        return bool(obj.encryption)


class UploadSerializer(serializers.Serializer):
    file = serializers.FileField(allow_empty_file=True, max_length=255)  # emptiness is checked by the validator
    sensitivity = serializers.ChoiceField(choices=Sensitivity.choices, default=Sensitivity.INTERNAL)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    department = serializers.RegexField(r"^[\w &.-]{0,60}$", required=False, allow_blank=True, default="",
                                        error_messages={"invalid": "Use letters, numbers, spaces and & . - only."})


class FileUpdateSerializer(serializers.Serializer):
    sensitivity = serializers.ChoiceField(choices=Sensitivity.choices, required=False)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True)
    department = serializers.RegexField(r"^[\w &.-]{0,60}$", required=False, allow_blank=True,
                                        error_messages={"invalid": "Use letters, numbers, spaces and & . - only."})


# ----------------------------------------------------------------------------- sharing
class ShareCreateSerializer(serializers.Serializer):
    recipients = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=25)
    message = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    expires_in_days = serializers.IntegerField(min_value=1, max_value=365, required=False, allow_null=True)
    max_downloads = serializers.IntegerField(min_value=1, max_value=100, required=False, allow_null=True)


def _person(user):
    return {"id": user.pk, "username": user.username, "name": user.get_full_name() or user.username,
            "department": user.department}


class FileShareSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    file = serializers.SerializerMethodField()
    sender = serializers.SerializerMethodField()
    recipient = serializers.SerializerMethodField()
    message = serializers.CharField()
    status = serializers.CharField()
    expires_at = serializers.DateTimeField(allow_null=True)
    max_downloads = serializers.IntegerField(allow_null=True)
    download_count = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    first_opened_at = serializers.DateTimeField(allow_null=True)
    last_downloaded_at = serializers.DateTimeField(allow_null=True)
    revoked_at = serializers.DateTimeField(allow_null=True)

    def get_file(self, obj):
        f = obj.file
        return {"id": f.pk, "original_filename": f.original_filename, "sensitivity": f.sensitivity,
                "size_bytes": f.size_bytes, "extension": f.extension, "encrypted": bool(f.encryption),
                "department": f.department}

    def get_sender(self, obj):
        return _person(obj.sender)

    def get_recipient(self, obj):
        return _person(obj.recipient)


class ColleagueSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    name = serializers.SerializerMethodField()
    department = serializers.CharField()
    clearance = serializers.CharField()
    role = serializers.CharField()

    def get_name(self, obj):
        return obj.get_full_name() or obj.username
