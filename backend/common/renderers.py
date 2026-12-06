"""
Wraps successful responses in {"success": true, "message": ..., "data": ...}.

Views may set `response.message = "..."` (or use common.responses.ok/created) for a specific
message. Responses that are already enveloped (errors, health check) pass through unchanged.
"""
from rest_framework.renderers import JSONRenderer

DEFAULT_MESSAGES = {200: "OK", 201: "Created", 202: "Accepted"}


class EnvelopeJSONRenderer(JSONRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if response is None or response.status_code == 204:
            return super().render(data, accepted_media_type, renderer_context)
        already_enveloped = isinstance(data, dict) and "success" in data and ("data" in data or "error_code" in data)
        if not already_enveloped and response.status_code < 400:
            data = {
                "success": True,
                "message": getattr(response, "message", None) or DEFAULT_MESSAGES.get(response.status_code, "OK"),
                "data": data,
            }
        return super().render(data, accepted_media_type, renderer_context)
