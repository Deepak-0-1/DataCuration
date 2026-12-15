"""Unicode and Devanagari-aware text normalization."""

from __future__ import annotations

import re
import unicodedata

# Invisible characters to strip unconditionally
_STRIP_INVISIBLE_RE = re.compile(r"[\ufeff\u200b\u00ad\u200e\u200f\u202a-\u202e\u2060-\u206f]")
# ZWJ/ZWNJ: keep only if adjacent to Devanagari (\u0900-\u097F)
_STRAY_ZW_RE = re.compile(r"(?<![\u0900-\u097F])[\u200c\u200d]+(?![\u0900-\u097F])")
_MULTI_SPACE_RE = re.compile(r"[ \t\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

_PUNCT_TRANS = str.maketrans({
    "“": '"',
    "”": '"',
    "‘": "'",
    "’": "'",
    "–": "-",
    "—": "-",
    "…": "...",
})


def normalize_text(text: str) -> str:
    """Normalize text so equivalent strings compare identically."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    text = _STRIP_INVISIBLE_RE.sub("", text)
    text = _STRAY_ZW_RE.sub("", text)
    text = text.translate(_PUNCT_TRANS)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()
