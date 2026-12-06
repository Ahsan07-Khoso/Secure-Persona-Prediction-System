from rest_framework.test import APIRequestFactory

from common.request import get_client_ip

factory = APIRequestFactory()


def test_forwarded_header_ignored_without_trusted_proxy(settings):
    settings.TRUSTED_PROXY_COUNT = 0
    request = factory.get("/", HTTP_X_FORWARDED_FOR="1.2.3.4", REMOTE_ADDR="10.0.0.5")
    assert get_client_ip(request) == "10.0.0.5"  # a client can't spoof its IP


def test_forwarded_header_used_behind_one_trusted_proxy(settings):
    settings.TRUSTED_PROXY_COUNT = 1
    request = factory.get("/", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9", REMOTE_ADDR="10.0.0.5")
    assert get_client_ip(request) == "203.0.113.9"  # the address our proxy saw, not the spoofed one
