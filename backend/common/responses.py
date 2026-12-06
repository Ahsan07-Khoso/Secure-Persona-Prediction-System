from rest_framework import status
from rest_framework.response import Response


def ok(data=None, message: str = "OK", http_status: int = status.HTTP_200_OK) -> Response:
    response = Response(data, status=http_status)
    response.message = message
    return response


def created(data=None, message: str = "Created") -> Response:
    return ok(data, message, status.HTTP_201_CREATED)
