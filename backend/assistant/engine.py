"""
The assistant's dialogue engine. Pure Python: database lookups go through a `DataProvider`
(assistant/data.py in production, a fake in tests), so the engine is unit-tested on its own.

Security: the engine never builds queries from the message. It only chooses an intent; each data
intent is a fixed, role-checked function that reads the signed-in user's OWN records (admins: the
organisation's). There is no language model, so there is nothing to "prompt-inject".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .knowledge import ADMIN_INTENTS, DATA_INTENTS, FAQ, SMALL_TALK, SUGGESTIONS_ADMIN, SUGGESTIONS_ANON, SUGGESTIONS_USER
from .nlu import IntentClassifier, extract_prediction_fields

MIN_SCORE = 0.24          # below this the assistant says it isn't sure
MAX_MESSAGE_CHARS = 500


@dataclass
class Viewer:
    authenticated: bool
    is_admin: bool = False
    name: str = ""


@dataclass
class Reply:
    text: str
    intent: str
    confidence: float = 0.0
    links: list[dict] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"reply": self.text, "intent": self.intent, "confidence": round(self.confidence, 3),
                "links": self.links, "suggestions": self.suggestions}


class DataProvider(Protocol):
    def answer(self, intent: str, message: str) -> tuple[str, list[tuple[str, str]]]:
        """Return (markdown text, [(label, route)])."""


def _examples() -> dict[str, list[str]]:
    examples = {key: entry["examples"] for key, entry in FAQ.items()}
    examples.update({key: entry["examples"] for key, entry in SMALL_TALK.items()})
    examples.update(DATA_INTENTS)
    return examples


_classifier: IntentClassifier | None = None


def classifier() -> IntentClassifier:
    global _classifier
    if _classifier is None:
        _classifier = IntentClassifier(_examples())
    return _classifier


def _suggestions(viewer: Viewer) -> list[str]:
    if not viewer.authenticated:
        return SUGGESTIONS_ANON[:4]
    return (SUGGESTIONS_ADMIN if viewer.is_admin else SUGGESTIONS_USER)[:4]


def _links(pairs, viewer: Viewer, admin_only: bool = False) -> list[dict]:
    if admin_only and not viewer.is_admin:
        return []
    return [{"label": label, "to": to} for label, to in pairs or []]


def detect(message: str) -> tuple[str, float]:
    """Choose an intent for a message (exposed for tests and analytics)."""
    fields = extract_prediction_fields(message)
    lowered = message.lower()
    if len(fields) >= 3 and ("predict" in lowered or "persona" in lowered or len(fields) == 4):
        return "predict_inline", 1.0
    ranked = classifier().rank(message, top=2)
    if not ranked:
        return "fallback", 0.0
    best = ranked[0]
    return (best.intent, best.score) if best.score >= MIN_SCORE else ("fallback", best.score)


def respond(message: str, viewer: Viewer, data: DataProvider | None = None) -> Reply:
    message = (message or "").strip()[:MAX_MESSAGE_CHARS]
    if not message:
        return Reply("Ask me anything about personas, your account or data security.", "empty", suggestions=_suggestions(viewer))
    intent, score = detect(message)
    name = f" {viewer.name}" if viewer.name else ""

    if intent == "greet":
        return Reply(f"Hello{name}! I'm the Secure Persona assistant. I can explain how the system works and "
                     f"answer questions about {'your organisation' if viewer.is_admin else 'your account'}.",
                     intent, score, suggestions=_suggestions(viewer))
    if intent == "thanks":
        return Reply("You're welcome! Anything else?", intent, score, suggestions=_suggestions(viewer))
    if intent == "bye":
        return Reply("Goodbye, and stay secure!", intent, score)
    if intent == "who":
        return Reply("I'm the built-in assistant of the Secure Persona Prediction and DLP System. I run entirely on "
                     "this server (no external AI service), answer from the system's own knowledge base, and only "
                     "read data you're allowed to see.", intent, score, suggestions=_suggestions(viewer))
    if intent == "help":
        lines = ["I can help with:", "- **How it works**: personas, predictions, encryption, detection rules",
                 "- **Account help**: password reset, email verification, two-factor, sessions"]
        if viewer.authenticated:
            lines.append("- **Your data**: latest persona, alerts, files, risk score, signed-in devices")
            lines.append("- **Quick prediction**: *predict age 38 income 75000 spending 82 activity 20*")
        if viewer.is_admin:
            lines.append("- **Admin**: security summary, open alerts, risky users, locked accounts, model metrics")
        return Reply("\n".join(lines), intent, score, suggestions=_suggestions(viewer))

    if intent in FAQ:
        entry = FAQ[intent]
        return Reply(entry["answer"], intent, score, links=_links(entry.get("links"), viewer, entry.get("admin_links", False)),
                     suggestions=_suggestions(viewer))

    if intent in DATA_INTENTS:
        if not viewer.authenticated:
            return Reply("Sign in first, and I'll answer that from your account.", intent, score,
                         links=[{"label": "Sign in", "to": "/login"}], suggestions=_suggestions(viewer))
        if intent in ADMIN_INTENTS and not viewer.is_admin:
            return Reply("That information is only available to administrators. I can tell you about **your own** "
                         "alerts, files, sessions and risk score.", intent, score, suggestions=SUGGESTIONS_USER[:4])
        if data is None:
            return Reply("I can't reach the data right now. Try again in a moment.", intent, score)
        text, links = data.answer(intent, message)
        return Reply(text, intent, score, links=_links(links, viewer), suggestions=_suggestions(viewer))

    return Reply("I'm not sure I understood. Try rephrasing, or pick one of these:", "fallback", score,
                 suggestions=_suggestions(viewer))
