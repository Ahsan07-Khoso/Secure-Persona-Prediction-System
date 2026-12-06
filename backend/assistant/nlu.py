"""
Offline natural-language understanding for the assistant (no external AI service).

Pipeline:  normalise -> tokenise -> stem -> expand synonyms -> TF-IDF vectors -> cosine similarity
against example phrases for every intent. Character trigrams are added to the vectors so small
typos ("pasword", "persona predicton") still match. Pure Python, no Django, fully unit-tested.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

STOPWORDS = {
    "a", "an", "the", "is", "are", "am", "was", "were", "be", "been", "do", "does", "did", "it", "its", "of", "to",
    "in", "on", "for", "and", "or", "with", "can", "could", "would", "should", "please", "pls", "plz", "tell", "show",
    "give", "what", "whats", "which", "how", "about", "this", "that", "there", "any", "some", "so", "just", "want",
    "need", "know", "let", "at", "by", "as", "from", "into", "kindly", "list", "get", "see",
}
# Deliberately NOT stopwords: "my/me/i" (they separate "what is MY persona" - a data question - from
# "what is a persona" - an explanation), "you" ("what can you do"), greetings, and why/who/when/where.

SYNONYMS = {
    "i": "self", "me": "self", "my": "self", "mine": "self", "myself": "self", "im": "self",
    "your": "you", "yourself": "you", "u": "you",
    "five": "5", "two": "2", "three": "3",
    "2fa": "twofactor", "mfa": "twofactor", "otp": "twofactor", "authenticator": "twofactor", "totp": "twofactor",
    "pwd": "password", "passcode": "password", "pass": "password",
    "signin": "login", "logon": "login", "log": "login", "sign": "login",
    "signup": "register", "registration": "register", "account": "account",
    "doc": "file", "document": "file", "docs": "file", "attachment": "file", "upload": "upload",
    "warning": "alert", "notification": "alert", "incident": "alert",
    "segment": "persona", "cluster": "persona", "group": "persona", "category": "persona",
    "k": "kmean", "hey": "hello", "hi": "hello", "salam": "hello", "assalam": "hello", "morning": "hello",
    "dlp": "leakage", "leak": "leakage", "exfiltration": "leakage",
    "device": "session", "devices": "session", "logged": "session",
    "encrypt": "encryption", "encrypted": "encryption", "aes": "encryption", "cipher": "encryption",
    "google": "social", "facebook": "social", "github": "social", "gmail": "social",
    "danger": "risk", "risky": "risk", "threat": "risk", "score": "score",
    "kmeans": "kmean", "k-means": "kmean", "accuracy": "accuracy", "f1": "accuracy",
    "thx": "thanks", "thank": "thanks", "ty": "thanks",
    "locked": "lock", "lockout": "lock", "blocked": "block", "denied": "deny", "forbidden": "deny",
}

_TOKEN = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)?")


def stem(word: str) -> str:
    """A tiny suffix stripper (enough for intent matching, deterministic and dependency-free)."""
    for suffix in ("ations", "ation", "ings", "ing", "ies", "edly", "ed", "ly", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            word = word[: -len(suffix)] + ("y" if suffix == "ies" else "")
            break
    return word


def tokens(text: str) -> list[str]:
    out = []
    for raw in _TOKEN.findall((text or "").lower().replace("k-means", "kmeans").replace("two factor", "2fa")
                              .replace("two-factor", "2fa").replace("sign in", "signin").replace("log in", "signin")
                              .replace("sign up", "signup").replace("e-mail", "email")):
        raw = raw.replace("'", "")
        if raw in STOPWORDS:
            continue
        word = SYNONYMS.get(raw, raw)
        word = stem(word)
        out.append(SYNONYMS.get(word, word))  # map again after stemming ("clusters" -> "cluster" -> "persona")
    return out


def trigrams(words: list[str]) -> list[str]:
    grams = []
    for w in words:
        padded = f"#{w}#"
        grams.extend(f"~{padded[i:i + 3]}" for i in range(len(padded) - 2))
    return grams


def features(text: str) -> Counter:
    words = tokens(text)
    bag = Counter(words)
    bag.update({g: 0.35 for g in trigrams(words)})  # typo tolerance, weighted below whole words
    return bag


@dataclass
class Match:
    intent: str
    score: float


class IntentClassifier:
    """TF-IDF + cosine similarity over example phrases; the best example decides each intent's score."""

    def __init__(self, examples: dict[str, list[str]]):
        self._docs: list[tuple[str, Counter]] = [(intent, features(p)) for intent, phrases in examples.items() for p in phrases]
        df: Counter = Counter()
        for _, bag in self._docs:
            df.update(set(bag))
        n = len(self._docs)
        self._idf = {term: math.log((1 + n) / (1 + count)) + 1 for term, count in df.items()}
        self._vectors = [(intent, self._weight(bag)) for intent, bag in self._docs]

    def _weight(self, bag: Counter) -> dict[str, float]:
        vec = {t: (1 + math.log(c)) * self._idf.get(t, 1.0) if c >= 1 else c * self._idf.get(t, 1.0) for t, c in bag.items() if c}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def rank(self, text: str, top: int = 3) -> list[Match]:
        query = self._weight(features(text))
        best: dict[str, float] = {}
        for intent, vec in self._vectors:
            score = sum(w * vec.get(t, 0.0) for t, w in query.items())
            if score > best.get(intent, 0.0):
                best[intent] = score
        return [Match(i, round(s, 4)) for i, s in sorted(best.items(), key=lambda kv: kv[1], reverse=True)[:top]]


# ----------------------------------------------------------------------------- entities
_NUMBER = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(k)?"
_FIELDS = {
    "age": r"\bage[d]?\b\s*(?:is|=|:|of)?\s*",
    "income": r"\b(?:income|salary|earn(?:s|ing)?)\b\s*(?:is|=|:|of)?\s*(?:rs\.?|pkr|\$)?\s*",
    "spending_score": r"\b(?:spending(?:\s*score)?|spend(?:ing)?|score)\b\s*(?:is|=|:|of)?\s*",
    "activity_frequency": r"\b(?:activity(?:\s*frequency)?|purchases|visits|frequency)\b\s*(?:is|=|:|of)?\s*",
}


def extract_prediction_fields(text: str) -> dict[str, float]:
    """Pull 'age 38, income 75k, spending 82, activity 20' style values out of a sentence."""
    text = (text or "").lower()
    found: dict[str, float] = {}
    for field, prefix in _FIELDS.items():
        m = re.search(prefix + _NUMBER, text)
        if m:
            value = float(m.group(1).replace(",", ""))
            if m.group(2):
                value *= 1000
            found[field] = value
    return found
