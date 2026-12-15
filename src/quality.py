"""Quality filtering with deliberate guards for proverbs, poems, and numeric tables."""

from __future__ import annotations

import re

_HTML_TAG_RE = re.compile(r"<(?:div|span|script|style|a|p|br|table|tr|td|html|head|body)\b[^>]*>", re.I)
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)
_CHAR_REPEAT_RE = re.compile(r"(.)\1{11,}")


def check_quality(text: str) -> tuple[bool, str]:
    """Return (keep, reason). Reason is 'ok' if kept, else the drop reason."""
    if not text or not text.strip():
        return False, "empty"

    if "\ufffd" in text:
        return False, "garbled_encoding"

    non_printable = sum(1 for ch in text if ord(ch) < 32 and ch not in ("\n", "\t"))
    if non_printable / max(len(text), 1) > 0.05:
        return False, "garbled_encoding"

    if len(_HTML_TAG_RE.findall(text)) >= 3:
        return False, "markup_boilerplate"

    words = text.split()
    if not words:
        return False, "empty"

    url_words = sum(1 for w in words if _URL_RE.match(w))
    if len(words) >= 4 and (url_words / len(words)) > 0.40:
        return False, "url_spam"

    if _CHAR_REPEAT_RE.search(text):
        return False, "extreme_repetition"

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 5:
        unique_ratio = len(set(lines)) / len(lines)
        if unique_ratio < 0.30:
            return False, "line_repetition"

    # Deliberate guard: allow short proverbs/poems (>=15 chars or >=3 words) and numeric tables
    if len(text) < 15 and len(words) < 3:
        return False, "too_short_noise"

    return True, "ok"
