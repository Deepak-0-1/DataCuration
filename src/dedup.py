"""Streaming exact and MinHash LSH near-duplicate detection."""

from __future__ import annotations

import hashlib
import zlib
from collections import defaultdict

_NUM_PERM = 64
_BANDS = 16
_ROWS = 4  # _BANDS * _ROWS == _NUM_PERM
_MERSENNE_PRIME = (1 << 61) - 1
_MAX_HASH = (1 << 32) - 1

# Deterministic hash coefficients
_COEFFS = [
    ((i * 2654435761 + 1) % _MERSENNE_PRIME, (i * 2246822519 + 7) % _MERSENNE_PRIME)
    for i in range(_NUM_PERM)
]


def _shingles(text: str, k: int = 5) -> set[int]:
    if len(text) < k:
        return {zlib.crc32(text.encode("utf-8")) & _MAX_HASH}
    return {zlib.crc32(text[i : i + k].encode("utf-8")) & _MAX_HASH for i in range(len(text) - k + 1)}


def _minhash_signature(shingles: set[int]) -> tuple[int, ...]:
    sig = []
    for a, b in _COEFFS:
        min_val = _MAX_HASH
        for s in shingles:
            val = ((a * s + b) % _MERSENNE_PRIME) & _MAX_HASH
            if val < min_val:
                min_val = val
        sig.append(min_val)
    return tuple(sig)


def jaccard_sim(a: set[int], b: set[int]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class StreamingDeduper:
    """Two-level streaming deduplicator: exact SHA-256 + MinHash LSH."""

    def __init__(self, threshold: float = 0.80) -> None:
        self.threshold = threshold
        self.exact_seen: dict[str, str] = {}
        self.buckets: list[dict[tuple[int, ...], list[str]]] = [defaultdict(list) for _ in range(_BANDS)]
        self.doc_shingles: dict[str, set[int]] = {}
        self.borderline_pairs: list[dict[str, object]] = []

    def check_and_add(self, doc_id: str, norm_text: str) -> tuple[bool, str, str]:
        """Return (is_dup, reason, dup_of_id)."""
        h = hashlib.sha256(norm_text.encode("utf-8")).hexdigest()
        if h in self.exact_seen:
            return True, "exact_duplicate", self.exact_seen[h]

        shingles = _shingles(norm_text)
        sig = _minhash_signature(shingles)

        candidates: set[str] = set()
        for b_idx in range(_BANDS):
            band_key = sig[b_idx * _ROWS : (b_idx + 1) * _ROWS]
            for cand_id in self.buckets[b_idx].get(band_key, ()):
                candidates.add(cand_id)

        best_id = ""
        best_sim = 0.0
        for cand_id in candidates:
            sim = jaccard_sim(shingles, self.doc_shingles[cand_id])
            if sim > best_sim:
                best_sim = sim
                best_id = cand_id

        if best_id and (self.threshold - 0.12) <= best_sim < (self.threshold + 0.12):
            if len(self.borderline_pairs) < 20:
                self.borderline_pairs.append({
                    "doc_a": best_id,
                    "doc_b": doc_id,
                    "jaccard": round(best_sim, 4),
                    "decision": "drop" if best_sim >= self.threshold else "keep",
                })

        if best_sim >= self.threshold:
            return True, "near_duplicate", best_id

        # Keep this document
        self.exact_seen[h] = doc_id
        self.doc_shingles[doc_id] = shingles
        for b_idx in range(_BANDS):
            band_key = sig[b_idx * _ROWS : (b_idx + 1) * _ROWS]
            self.buckets[b_idx][band_key].append(doc_id)

        return False, "", ""
