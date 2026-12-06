"""The response envelope and error handler, exercised through small throwaway views."""
import json

import pytest
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.generics import ListAPIView
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from common.exceptions import PolicyBlocked
from common.permissions import IsAdmin
from common.responses import created, ok

factory = APIRequestFactory()


def call(view_cls, method="get", user=None, data=None, path="/api/x/"):
    request = getattr(factory, method)(path, data or {}, format="json")
    if user is not None:
        force_authenticate(request, user=user)
    response = view_cls.as_view()(request)
    response.render()
    return response.status_code, json.loads(response.content)


class OkView(APIView):
    permission_classes: list = []

    def get(self, request):
        return ok({"value": 1}, "Loaded")

    def post(self, request):
        return created({"id": 7})


class InputSerializer(serializers.Serializer):
    age = serializers.IntegerField(min_value=18)


class ValidateView(APIView):
    permission_classes: list = []

    def post(self, request):
        InputSerializer(data=request.data).is_valid(raise_exception=True)
        return ok()


class AdminOnlyView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return ok()


class CrashView(APIView):
    permission_classes: list = []

    def get(self, request):
        raise RuntimeError("secret database path /var/lib/mysql leaked")


class PolicyView(APIView):
    permission_classes: list = []

    def get(self, request):
        raise PolicyBlocked()


class MissingView(APIView):
    permission_classes: list = []

    def get(self, request):
        raise NotFound()


class NumberList(ListAPIView):
    permission_classes: list = []

    def get_queryset(self):
        return list(range(45))

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(page)


def test_success_is_wrapped_with_custom_message():
    status, body = call(OkView)
    assert status == 200
    assert body == {"success": True, "message": "Loaded", "data": {"value": 1}}


def test_created_uses_201():
    status, body = call(OkView, "post")
    assert status == 201 and body["message"] == "Created" and body["data"] == {"id": 7}


def test_validation_error_envelope_lists_field_errors():
    status, body = call(ValidateView, "post", data={"age": 10})
    assert status == 400
    assert body["success"] is False and body["error_code"] == "VALIDATION_ERROR"
    assert "age" in body["errors"] and isinstance(body["errors"]["age"], list)


def test_unauthenticated_request_gets_401_envelope():
    status, body = call(AdminOnlyView)
    assert status == 401 and body["error_code"] == "AUTHENTICATION_REQUIRED"


@pytest.mark.django_db
def test_non_admin_gets_403(user):
    status, body = call(AdminOnlyView, user=user)
    assert status == 403 and body["error_code"] == "PERMISSION_DENIED"


@pytest.mark.django_db
def test_admin_passes(admin_user):
    status, _ = call(AdminOnlyView, user=admin_user)
    assert status == 200


def test_unhandled_exception_returns_generic_500_without_details():
    status, body = call(CrashView)
    assert status == 500 and body["error_code"] == "SERVER_ERROR"
    assert "mysql" not in json.dumps(body).lower()


def test_domain_exception_code():
    status, body = call(PolicyView)
    assert status == 403 and body["error_code"] == "POLICY_BLOCKED"


def test_not_found_code():
    status, body = call(MissingView)
    assert status == 404 and body["error_code"] == "NOT_FOUND"


def test_pagination_shape():
    status, body = call(NumberList, path="/api/x/?page=3&page_size=20")
    assert status == 200
    data = body["data"]
    assert data["results"] == list(range(40, 45))
    assert (data["count"], data["page"], data["page_size"], data["total_pages"]) == (45, 3, 20, 3)


def test_page_size_is_capped():
    _, body = call(NumberList, path="/api/x/?page_size=1000")
    assert body["data"]["page_size"] == 100
