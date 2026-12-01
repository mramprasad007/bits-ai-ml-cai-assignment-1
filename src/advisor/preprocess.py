"""Input preprocessing and validation (L1-L3 input handling).

* normalises whitespace / strips control characters
* rejects empty input and truncates over-long input (MAX_INPUT_CHARS)
* detects and redacts sensitive personal data (card / account / Aadhaar / PAN / phone / e-mail) BEFORE anything
  is stored in memory or sent to the LLM

Owner: Ram Prasad M (2025aa05720)
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

PII_PATTERNS: dict[str, re.Pattern] = {
    "card number": re.compile(r"\b(?:\d[ -]?){15,16}\b"),
    "Aadhaar number": re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b"),
    "PAN": re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE),
    "phone number": re.compile(r"(?:\+91[ -]?)?\b[6-9]\d{9}\b"),
    "e-mail address": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),
    "password / OTP": re.compile(r"\b(?:password|passcode|otp|pin|cvv)\b\s*(?:is|:)?\s*\S+", re.IGNORECASE),
    # last: any other long digit run (checked after phone / card so those get the specific label)
    "account number": re.compile(r"\b\d{9,18}\b"),
}


@dataclass
class Preprocessed:
    text: str                       # cleaned, redacted text used by the rest of the pipeline
    original_chars: int
    empty: bool = False
    truncated: bool = False
    pii: list[str] = field(default_factory=list)


def preprocess(raw: str | None, max_chars: int = 500) -> Preprocessed:
    raw = raw or ""
    text = "".join(ch for ch in unicodedata.normalize("NFKC", raw) if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    text = re.sub(r"\s+", " ", text).strip()
    out = Preprocessed(text=text, original_chars=len(raw))
    if not text or not re.search(r"[A-Za-z0-9]", text):
        out.empty = True
        out.text = ""
        return out
    if len(text) > max_chars:
        out.truncated = True
        text = text[:max_chars].rsplit(" ", 1)[0]
    for kind, pattern in PII_PATTERNS.items():
        if pattern.search(text):
            # amounts like "1,50,000" or "35000" are never matched: patterns need 9+ contiguous digits / a format
            out.pii.append(kind)
            text = pattern.sub(f"[{kind} removed]", text)
    out.text = text
    return out
