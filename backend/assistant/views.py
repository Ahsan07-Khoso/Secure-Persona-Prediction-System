"""POST /api/assistant/chat/ - the offline assistant. Works signed out (general help) and signed in."""
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from common.permissions import is_admin
from common.responses import ok

from .data import DjangoDataProvider
from .engine import MAX_MESSAGE_CHARS, Viewer, respond


class ChatSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=MAX_MESSAGE_CHARS, allow_blank=True)


ChatReply = inline_serializer("ChatReply", {
    "reply": serializers.CharField(), "intent": serializers.CharField(), "confidence": serializers.FloatField(),
    "links": serializers.ListField(child=serializers.DictField()), "suggestions": serializers.ListField(child=serializers.CharField()),
})


class ChatView(APIView):
    permission_classes = [AllowAny]  # anonymous visitors get general answers; data answers need sign-in
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    @extend_schema(tags=["assistant"], summary="Ask the assistant", request=ChatSerializer, responses={200: ChatReply})
    def post(self, request):
        serializer = ChatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user if request.user and request.user.is_authenticated else None
        viewer = Viewer(authenticated=user is not None, is_admin=is_admin(user),
                        name=(user.first_name or user.username) if user else "")
        reply = respond(serializer.validated_data["message"], viewer, DjangoDataProvider(request) if user else None)
        # Messages are not stored (privacy); only the chosen intent is kept in server logs for tuning.
        return ok(reply.as_dict())
