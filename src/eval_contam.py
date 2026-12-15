"""Eval set holdout and multi-method contamination detection (exact, norm, near, cross-script)."""

from __future__ import annotations

import hashlib
import re

from src.dedup import _shingles, jaccard_sim

# Lightweight Devanagari -> Latin phonetic mapping for cross-script leak detection
_DEVA_MAP = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "अं": "am", "अः": "ah",
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ं": "n", "ँ": "n", "ः": "h", "्": "", "़": "", "।": ".", "॥": ".",
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4", "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
}
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")


def deva_to_latin(text: str) -> str:
    """Phonetic Devanagari-to-Latin transliteration for cross-script matching."""
    out = []
    for ch in text.lower():
        out.append(_DEVA_MAP.get(ch, ch))
    joined = "".join(out)
    return _NON_ALNUM_RE.sub(" ", joined).strip()


def should_hold_out_for_eval(doc_id: str, lang: str, current_eval_counts: dict[str, int], target_total: int = 200) -> bool:
    """Deterministically select ~200 eval items (140 hi, 60 hi-Latn) before training."""
    total = sum(current_eval_counts.values())
    if total >= target_total:
        return False
    if lang == "hi" and current_eval_counts.get("hi", 0) >= 140:
        return False
    if lang == "hi-Latn" and current_eval_counts.get("hi-Latn", 0) >= 60:
        return False
    if lang not in ("hi", "hi-Latn"):
        return False

    h = int(hashlib.sha256(doc_id.encode("utf-8")).hexdigest()[:8], 16)
    return (h % 40) == 0


def check_contamination(
    eval_items: list[dict],
    train_docs: list[dict],
    near_threshold: float = 0.75,
    cross_script_threshold: float = 0.55,
) -> tuple[list[dict], set[str]]:
    """
    Check eval_items against train_docs for exact, normalized, near-copy, and cross-script leaks.
    Returns (contamination_records, leaking_train_ids).
    """
    # Index training docs
    train_by_hash: dict[str, list[str]] = {}
    train_shingles: dict[str, set[int]] = {}
    train_latin_shingles: dict[str, set[int]] = {}

    for doc in train_docs:
        tid = doc["id"]
        text = doc["text"]
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        train_by_hash.setdefault(h, []).append(tid)
        train_shingles[tid] = _shingles(text, k=5)
        train_latin_shingles[tid] = _shingles(deva_to_latin(text), k=4)

    contamination_records: list[dict] = []
    leaking_train_ids: set[str] = set()

    for ev in eval_items:
        eid = ev["id"]
        etext = ev["text"]
        ehash = hashlib.sha256(etext.encode("utf-8")).hexdigest()
        eshingles = _shingles(etext, k=5)
        elatin_shingles = _shingles(deva_to_latin(etext), k=4)

        matched_ids: list[str] = []
        methods: set[str] = set()

        if ehash in train_by_hash:
            for tid in train_by_hash[ehash]:
                matched_ids.append(tid)
                methods.add("exact_or_normalized")

        for doc in train_docs:
            tid = doc["id"]
            if tid in matched_ids:
                continue
            sim = jaccard_sim(eshingles, train_shingles[tid])
            if sim >= near_threshold:
                matched_ids.append(tid)
                methods.add("near_copy")
                continue

            if ev["lang"] != doc["lang"] and {ev["lang"], doc["lang"]} == {"hi", "hi-Latn"}:
                csim = jaccard_sim(elatin_shingles, train_latin_shingles[tid])
                if csim >= cross_script_threshold:
                    matched_ids.append(tid)
                    methods.add("cross_script")

        if matched_ids:
            leaking_train_ids.update(matched_ids)
            contamination_records.append({
                "eval_id": eid,
                "train_ids": sorted(set(matched_ids)),
                "method": ",".join(sorted(methods)),
            })

    return contamination_records, leaking_train_ids
