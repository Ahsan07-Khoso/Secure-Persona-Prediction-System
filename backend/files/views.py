from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from common.permissions import is_admin
from common.responses import created, ok
from common.throttles import ScopedActionThrottle

from common.tenancy import tenant_filter

from . import policy, services
from .filters import FileFilter
from .models import FileShare, ProtectedFile
from .serializers import (
    ColleagueSerializer, FileShareSerializer, FileUpdateSerializer, ProtectedFileSerializer, ShareCreateSerializer,
    UploadSerializer,
)

TAG = ["files"]


@extend_schema_view(list=extend_schema(tags=TAG, summary="Files you may see"))
class FileViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    Lists show only files the user may open. Detail, download, edit and delete look the file up
    among ALL files, so an attempt on someone else's confidential file is recognised, blocked and
    raised as a security event (instead of silently returning 404).
    """

    serializer_class = ProtectedFileSerializer
    filterset_class = FileFilter
    ordering_fields = ["uploaded_at", "original_filename", "size_bytes", "sensitivity"]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_classes = [ScopedActionThrottle]
    throttle_scope = "upload"
    throttle_actions = ("create",)
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        # Another organisation's files don't exist for this user (404), whatever their sensitivity.
        qs = tenant_filter(ProtectedFile.objects.select_related("owner"), self.request.user).order_by("-uploaded_at")
        return policy.visible_to(self.request.user, qs) if self.action == "list" else qs

    @extend_schema(tags=TAG, summary="Upload a protected file", request={"multipart/form-data": UploadSerializer},
                   responses={201: ProtectedFileSerializer, 413: OpenApiResponse(description="FILE_TOO_LARGE"),
                              415: OpenApiResponse(description="UNSUPPORTED_FILE_TYPE"), 403: OpenApiResponse(description="POLICY_BLOCKED")})
    def create(self, request):
        serializer = UploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        f = services.upload_file(request, d["file"], d["sensitivity"], d.get("description", ""),
                                 department=d.get("department", ""))
        return created(ProtectedFileSerializer(f, context={"request": request}).data, f"{f.original_filename} uploaded.")

    @extend_schema(tags=TAG, summary="File details", responses={200: ProtectedFileSerializer})
    def retrieve(self, request, pk=None):
        f = self.get_object()
        services.ensure_viewable(request, f)
        return ok(ProtectedFileSerializer(f, context={"request": request}).data)

    @extend_schema(tags=TAG, summary="Change sensitivity or description", request=FileUpdateSerializer,
                   responses={200: ProtectedFileSerializer})
    def partial_update(self, request, pk=None):
        f = self.get_object()
        serializer = FileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        f = services.update_file(request, f, serializer.validated_data)
        return ok(ProtectedFileSerializer(f, context={"request": request}).data, "File updated.")

    @extend_schema(tags=TAG, summary="Delete a file (soft delete; kept for audit)", responses={204: None})
    def destroy(self, request, pk=None):
        services.delete_file(request, self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(tags=TAG, summary="Download (authorised, integrity-checked, audited)",
                   responses={(200, "application/octet-stream"): OpenApiResponse(description="File content"),
                              403: OpenApiResponse(description="POLICY_BLOCKED")})
    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        return services.download_file(request, self.get_object())

    @extend_schema(tags=TAG, summary="Send this file to colleagues (checked by the data protection policy)",
                   request=ShareCreateSerializer, responses={201: FileShareSerializer(many=True),
                                                             403: OpenApiResponse(description="POLICY_BLOCKED")})
    @action(detail=True, methods=["post"])
    def share(self, request, pk=None):
        from django.contrib.auth import get_user_model

        f = self.get_object()
        serializer = ShareCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        ids = list(dict.fromkeys(d["recipients"]))
        people = {u.pk: u for u in tenant_filter(get_user_model().objects.filter(pk__in=ids), request.user)}
        missing = [i for i in ids if i not in people]
        if missing:
            raise ValidationError({"recipients": ["Some recipients don't exist in your organisation."]})
        shares = services.share_file(request, f, recipients=[people[i] for i in ids], message=d.get("message", ""),
                                     expires_in_days=d.get("expires_in_days"), max_downloads=d.get("max_downloads"))
        names = ", ".join(s.recipient.username for s in shares)
        return created(FileShareSerializer(shares, many=True).data, f"{f.original_filename} shared with {names}.")

    def get_throttles(self):
        if self.action == "share":
            self.throttle_scope = "share"
            return [ScopedRateThrottle()]
        return super().get_throttles()


@extend_schema_view(list=extend_schema(tags=TAG, summary="Shared files: ?box=received (default), sent, or all (admins)"))
class FileShareViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = FileShareSerializer
    ordering_fields = ["created_at"]

    def get_queryset(self):
        user = self.request.user
        qs = FileShare.objects.select_related("file", "sender", "recipient").order_by("-created_at")
        box = self.request.query_params.get("box", "received")
        if box == "all" and is_admin(user):
            return tenant_filter(qs, user)
        if box == "sent":
            return qs.filter(sender=user)
        if self.action in ("revoke",):
            return tenant_filter(qs, user) if is_admin(user) else qs.filter(sender=user)
        return qs.filter(recipient=user, file__is_deleted=False)

    @extend_schema(tags=TAG, summary="Withdraw a share (sender or administrator)", request=None,
                   responses={200: FileShareSerializer})
    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        share = self.get_object()
        services.revoke_share(request, share)
        share.refresh_from_db()
        return ok(FileShareSerializer(share).data, f"{share.recipient.username} can no longer open this file.")

    @extend_schema(tags=TAG, summary="Download a file shared with you (limits and policy re-checked)",
                   responses={(200, "application/octet-stream"): OpenApiResponse(description="File content"),
                              403: OpenApiResponse(description="POLICY_BLOCKED")})
    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        share = FileShare.objects.select_related("file", "sender", "recipient").filter(pk=pk).first()
        if share is None or share.recipient_id != request.user.pk:
            from rest_framework.exceptions import NotFound

            raise NotFound()
        return services.download_shared(request, share)


class ColleaguesView(mixins.ListModelMixin, viewsets.GenericViewSet):
    """People in your organisation you can send files to (for the share dialog)."""

    serializer_class = ColleagueSerializer
    search_fields = ["username", "first_name", "last_name", "email", "department"]
    pagination_class = None

    def get_queryset(self):
        from django.contrib.auth import get_user_model

        return (tenant_filter(get_user_model().objects.filter(is_active=True), self.request.user)
                .exclude(pk=self.request.user.pk).order_by("first_name", "username"))

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        return ok(ColleagueSerializer(qs[:50], many=True).data)

