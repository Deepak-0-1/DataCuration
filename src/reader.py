"""Streaming raw corpus reader with malformed-record tolerance."""

from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

_TEXT_KEYS = ("text", "content", "input", "hinglish", "sentence", "body", "document")


@dataclass
class RawRecord:
    doc_id: str
    text: str
    source: str


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_text(obj: dict) -> str | None:
    for key in _TEXT_KEYS:
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return None


def stream_raw_dir(raw_dir: Path, stats: dict[str, int]) -> Iterator[RawRecord]:
    """Stream records deterministically from all supported files in raw_dir."""
    files = sorted(
        p for p in raw_dir.iterdir()
        if p.is_file() and p.name != "sources.json" and (
            p.name.endswith(".jsonl") or p.name.endswith(".jsonl.gz") or p.name.endswith(".txt")
        )
    )

    for path in files:
        source_name = path.name
        file_prefix = file_sha256(path)[:8]
        opener = gzip.open if path.name.endswith(".gz") else open

        with opener(path, "rt", encoding="utf-8", errors="replace") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                doc_id = f"{source_name}:{file_prefix}:{idx}"

                if path.name.endswith(".txt"):
                    stats["total_read"] += 1
                    yield RawRecord(doc_id=doc_id, text=line, source=source_name)
                    continue

                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    stats["malformed_skipped"] += 1
                    continue

                if not isinstance(obj, dict):
                    stats["malformed_skipped"] += 1
                    continue

                text = _extract_text(obj)
                if text is None:
                    stats["malformed_skipped"] += 1
                    continue

                stats["total_read"] += 1
                yield RawRecord(doc_id=doc_id, text=text, source=source_name)
