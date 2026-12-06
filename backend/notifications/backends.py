"""
Brevo (formerly Sendinblue) transactional email over HTTPS.

Some hosts block outgoing SMTP ports on free plans (Render's free web services block ports 25,
465 and 587), so SMTP can't be used there. This backend sends through Brevo's REST API on port
443 instead. Set EMAIL_PROVIDER=brevo and BREVO_API_KEY; the sender address in DEFAULT_FROM_EMAIL
must be a sender verified in the Brevo account.
"""
import json
import urllib.error
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

API_URL = "https://api.brevo.com/v3/smtp/email"


def build_payload(message) -> dict:
    name, address = parseaddr(message.from_email or settings.DEFAULT_FROM_EMAIL)
    html = next((content for content, mime in getattr(message, "alternatives", []) if mime == "text/html"), None)
    payload = {
        "sender": {"name": name or "Secure Persona", "email": address},
        "to": [{"email": parseaddr(r)[1]} for r in message.to],
        "subject": message.subject,
    }
    # Brevo takes one body type per request; prefer HTML when the message has one.
    if html:
        payload["htmlContent"] = html
    else:
        payload["textContent"] = message.body
    return payload


class BrevoEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        api_key = getattr(settings, "BREVO_API_KEY", "")
        if not api_key:
            if self.fail_silently:
                return 0
            raise RuntimeError("BREVO_API_KEY is not set.")
        sent = 0
        for message in email_messages:
            request = urllib.request.Request(
                API_URL, data=json.dumps(build_payload(message)).encode(), method="POST",
                headers={"api-key": api_key, "content-type": "application/json", "accept": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - fixed https URL
                    if 200 <= response.status < 300:
                        sent += 1
            except (urllib.error.URLError, TimeoutError) as exc:
                if not self.fail_silently:
                    detail = getattr(exc, "code", None) or getattr(exc, "reason", exc)
                    raise RuntimeError(f"Brevo API error: {detail}") from exc
        return sent
