"""
Consistent error envelope for every API error:

    {"success": false, "message": "...", "error_code": "...", "errors": {...}}

Unexpected exceptions are logged with a traceback server-side and returned as a generic 500,
so stack traces, SQL or file paths never reach the client.
"""
import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("api.errors")


# ---------------------------------------------------------------- domain exceptions
class PolicyBlocked(exceptions.APIException):
    """A data-protection rule blocked the request (e.g. confidential file access)."""
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "This request was blocked by a data protection policy."
    default_code = "POLICY_BLOCKED"


class AccountLocked(exceptions.APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "This account is temporarily locked after repeated failed sign-ins."
    default_code = "ACCOUNT_LOCKED"


class AccountDisabled(exceptions.APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "This account has been deactivated."
    default_code = "ACCOUNT_DISABLED"


class ModelUnavailable(exceptions.APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "No trained persona model is active."
    default_code = "MODEL_UNAVAILABLE"


class InvalidState(exceptions.APIException):
    """The object is not in a state that allows this action (e.g. resolving a resolved alert)."""
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This action isn't allowed in the object's current state."
    default_code = "INVALID_STATE"


class UnsupportedFileType(exceptions.APIException):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    default_detail = "This file type isn't allowed."
    default_code = "UNSUPPORTED_FILE_TYPE"


class FileTooLarge(exceptions.APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "The file is larger than the upload limit."
    default_code = "FILE_TOO_LARGE"


# ---------------------------------------------------------------- mapping
_CODE_BY_CLASS = [
    (exceptions.ValidationError, "VALIDATION_ERROR", "Validation failed."),
    (exceptions.NotAuthenticated, "AUTHENTICATION_REQUIRED", "Sign in to continue."),
    (exceptions.AuthenticationFailed, "AUTHENTICATION_FAILED", None),
    (exceptions.PermissionDenied, "PERMISSION_DENIED", "You don't have permission to do that."),
    (exceptions.NotFound, "NOT_FOUND", "Not found."),
    (exceptions.MethodNotAllowed, "METHOD_NOT_ALLOWED", None),
    (exceptions.Throttled, "THROTTLED", None),
    (exceptions.ParseError, "PARSE_ERROR", None),
    (exceptions.UnsupportedMediaType, "UNSUPPORTED_MEDIA_TYPE", None),
]


def _field_errors(detail) -> dict:
    """Normalise DRF error detail into {field: [messages]}."""
    if isinstance(detail, dict):
        return {str(k): [str(m) for m in (v if isinstance(v, list) else [v])] for k, v in detail.items()}
    if isinstance(detail, list):
        return {"non_field_errors": [str(m) for m in detail]}
    return {}


def envelope_error(message: str, error_code: str, http_status: int, errors: dict | None = None) -> Response:
    return Response(
        {"success": False, "message": message, "error_code": error_code, "errors": errors or {}},
        status=http_status,
    )


def api_exception_handler(exc, context):
    # Translate Django exceptions the way DRF does.
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)
    if response is None:
        view = context.get("view")
        logger.exception("Unhandled API error in %s", view.__class__.__name__ if view else "unknown view")
        return envelope_error("The server hit an error. Try again later.", "SERVER_ERROR", 500)

    # SimpleJWT token errors carry their own code.
    code = None
    message = None
    detail = getattr(exc, "detail", None)
    if getattr(exc, "default_code", None) in {"token_not_valid"} or (
        isinstance(detail, dict) and detail.get("code") == "token_not_valid"
    ):
        code, message = "TOKEN_INVALID", "Your session has expired. Sign in again."

    if code is None:
        for cls, mapped_code, mapped_message in _CODE_BY_CLASS:
            if isinstance(exc, cls):
                code, message = mapped_code, mapped_message
                break

    if code is None and isinstance(exc, exceptions.APIException):
        code = str(exc.default_code).upper()

    errors = _field_errors(detail) if isinstance(exc, exceptions.ValidationError) else {}
    if message is None:
        message = str(detail) if isinstance(detail, str) else str(getattr(exc, "default_detail", "Request failed."))

    response.data = {"success": False, "message": message, "error_code": code or "ERROR", "errors": errors}
    return response


class InvalidCredentials(exceptions.APIException):
    """Wrong username/email or password. Deliberately doesn't say which part was wrong."""
    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "The username/email or password is incorrect."
    default_code = "AUTHENTICATION_FAILED"


class SessionInvalid(exceptions.APIException):
    """Missing, expired or revoked refresh token."""
    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Your session has ended. Sign in again."
    default_code = "TOKEN_INVALID"


class EmailNotVerified(exceptions.APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Confirm your email address first. We sent you a verification link."
    default_code = "EMAIL_NOT_VERIFIED"


class MfaInvalid(exceptions.APIException):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "That verification code isn't valid. Enter the current code from your authenticator app."
    default_code = "MFA_INVALID"


class LinkInvalid(exceptions.APIException):
    """An email link (verification / password reset) is invalid, used or expired."""
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "This link is invalid or has already been used."
    default_code = "LINK_INVALID"


class OrganizationSuspended(exceptions.APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Your organisation's access is suspended. Contact your administrator."
    default_code = "ORGANIZATION_SUSPENDED"


class MfaSetupRequired(exceptions.APIException):
    """The organisation requires two-factor authentication and this account hasn't set it up yet."""
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Your organisation requires two-factor authentication. Turn it on in Settings to continue."
    default_code = "MFA_SETUP_REQUIRED"


class StepUpFailed(exceptions.APIException):
    """Re-entering the password to view protected data failed."""
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "The password is incorrect."
    default_code = "STEP_UP_FAILED"
