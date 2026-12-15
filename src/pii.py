"""PII redaction for Indian phone numbers, emails, Aadhaar, and PAN."""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR_RE = re.compile(r"(?<!\d)[2-9][0-9]{3}[\s-]?[0-9]{4}[\s-]?[0-9]{4}(?!\d)")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?|91[\s-]?|0)?[6-9][0-9]{9}(?!\d)")


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    """Redact Indian PII while preserving non-PII numbers."""
    counts = {"email": 0, "pan": 0, "aadhaar": 0, "phone": 0}

    text, counts["email"] = _EMAIL_RE.subn("<EMAIL>", text)
    text, counts["pan"] = _PAN_RE.subn("<PAN>", text)
    text, counts["aadhaar"] = _AADHAAR_RE.subn("<AADHAAR>", text)
    text, counts["phone"] = _PHONE_RE.subn("<PHONE>", text)

    return text, counts
