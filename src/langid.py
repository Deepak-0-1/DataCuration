"""Script and lexicon-based language identification for {hi, hi-Latn, en, other}."""

from __future__ import annotations

import re

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_WORD_RE = re.compile(r"[A-Za-z']+")

HINGLISH_MARKERS = frozenset({
    "hai", "hain", "nahi", "nahin", "nhi", "kya", "aur", "mein", "bhi",
    "toh", "yaar", "bhai", "kar", "karo", "karna", "raha", "rahi", "rahe",
    "tha", "thi", "hoga", "hogi", "kuch", "sab", "abhi", "yeh", "ye",
    "woh", "wo", "kaise", "kahan", "kyun", "kyu", "kyunki", "lekin",
    "ko", "ka", "ki", "ke", "pe", "ne", "ho", "hua", "hui", "gaya",
    "gayi", "achha", "accha", "theek", "thik", "bohot", "bahut", "zyada",
    "kam", "agar", "phir", "fir", "jab", "tab", "hum", "tum", "aap", "unka",
    "mera", "tera", "hamara", "apna", "koi", "kisi", "baat", "din", "waqt",
    "log", "kaam", "ghar", "paani", "dost", "pyar", "dil", "zindagi", "khush",
    "sahi", "galat", "mat", "haan", "han", "ji", "mujhe", "tujhe", "unhe",
    "isme", "usme", "wala", "wali", "wale", "chahiye", "chahte", "samajh",
    "dekh", "dekho", "sun", "suno", "bol", "bolo", "chal", "chalo", "aaj",
    "kal", "subah", "raat", "shukriya", "dhanyawad", "namaste", "arre", "arey",
})


def detect_lang(text: str) -> str:
    """Classify text into exactly one of: hi, hi-Latn, en, other."""
    if not text:
        return "other"

    deva_count = len(_DEVANAGARI_RE.findall(text))
    latin_count = len(_LATIN_RE.findall(text))
    alpha_count = deva_count + latin_count

    if alpha_count == 0:
        return "other"

    deva_ratio = deva_count / alpha_count
    if deva_ratio >= 0.25 or (deva_count >= 5 and deva_ratio >= 0.15):
        return "hi"

    latin_ratio = latin_count / alpha_count
    if latin_ratio >= 0.50:
        words = [w.lower() for w in _WORD_RE.findall(text)]
        if not words:
            return "other"
        hits = sum(1 for w in words if w in HINGLISH_MARKERS)
        if hits >= 2 or (hits >= 1 and (hits / len(words)) >= 0.08):
            return "hi-Latn"
        return "en"

    return "other"
