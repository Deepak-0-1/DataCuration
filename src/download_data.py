"""Download public Hindi and Hinglish corpora into raw_dir with provenance metadata."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

HF_ROWS_URL = "https://datasets-server.huggingface.co/rows"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_hf_rows(
    dataset: str,
    config: str,
    split: str,
    target_count: int,
    out_path: Path,
    text_field: str,
    batch_size: int = 100,
) -> int:
    """Fetch rows from HuggingFace Datasets Server API and write raw JSONL.gz."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fetched = 0
    offset = 0
    session = requests.Session()
    session.headers.update({"User-Agent": "flam-indic-curation/1.0"})

    with gzip.open(out_path, "wt", encoding="utf-8") as gz:
        while fetched < target_count:
            length = min(batch_size, target_count - fetched)
            params = {
                "dataset": dataset,
                "config": config,
                "split": split,
                "offset": offset,
                "length": length,
            }
            for attempt in range(4):
                try:
                    resp = session.get(HF_ROWS_URL, params=params, timeout=30)
                    if resp.status_code == 429:
                        time.sleep(2 ** (attempt + 1))
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    break
                except Exception as exc:
                    if attempt == 3:
                        print(f"[warn] Stopping {dataset} at offset {offset}: {exc}", file=sys.stderr)
                        return fetched
                    time.sleep(2 ** attempt)
            else:
                return fetched

            rows: list[dict[str, Any]] = data.get("rows", [])
            if not rows:
                break

            for item in rows:
                row = item.get("row", {})
                val = row.get(text_field)
                if not val and isinstance(row.get("translation"), dict):
                    val = row["translation"].get(text_field) or row["translation"].get("hi_ng")
                if not val:
                    for k in ("text", "hi_ng", "hinglish", "input", "sentence", "content"):
                        if isinstance(row.get(k), str) and row[k].strip():
                            val = row[k]
                            break
                if isinstance(val, str) and val.strip():
                    gz.write(json.dumps({"text": val}, ensure_ascii=False) + "\n")
                    fetched += 1
            if fetched == 0:
                print(f"  [warn] No matching text field in {dataset}, stopping.", file=sys.stderr)
                break
            offset += len(rows)
            if fetched % 1000 == 0 or fetched >= target_count:
                print(f"  {dataset}: {fetched}/{target_count} rows", flush=True)
            time.sleep(0.1)

    return fetched


def fetch_hi_wikipedia_api(target_count: int, out_path: Path) -> int:
    """Fetch Hindi Wikipedia articles via Wikimedia Action API (deterministic allpages)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    url = "https://hi.wikipedia.org/w/api.php"
    session = requests.Session()
    session.headers.update({"User-Agent": "flam-indic-curation/1.0 (contact: local)"})

    fetched = 0
    gapcontinue = ""

    with gzip.open(out_path, "wt", encoding="utf-8") as gz:
        while fetched < target_count:
            params: dict[str, Any] = {
                "action": "query",
                "format": "json",
                "generator": "allpages",
                "gapnamespace": 0,
                "gaplimit": 20,
                "prop": "extracts",
                "explaintext": 1,
                "exlimit": 20,
            }
            if gapcontinue:
                params["gapcontinue"] = gapcontinue

            for attempt in range(4):
                try:
                    resp = session.get(url, params=params, timeout=30)
                    resp.raise_for_status()
                    data = resp.json()
                    break
                except Exception as exc:
                    if attempt == 3:
                        print(f"[warn] Stopping hi.wikipedia at {fetched}: {exc}", file=sys.stderr)
                        return fetched
                    time.sleep(2 ** attempt)
            else:
                return fetched

            pages = data.get("query", {}).get("pages", {})
            for page in pages.values():
                text = page.get("extract", "")
                if isinstance(text, str) and text.strip():
                    gz.write(json.dumps({"id": page.get("pageid"), "title": page.get("title"), "text": text}, ensure_ascii=False) + "\n")
                    fetched += 1
                    if fetched >= target_count:
                        break

            if fetched % 1000 < 20 or fetched >= target_count:
                print(f"  hi.wikipedia.org: {fetched}/{target_count} docs", flush=True)

            cont = data.get("continue", {}).get("gapcontinue")
            if not cont:
                break
            gapcontinue = cont
            time.sleep(0.05)

    return fetched


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Hindi and Hinglish raw corpora.")
    parser.add_argument("raw_dir", nargs="?", default="raw", help="Output directory for raw files")
    parser.add_argument("--hi-count", type=int, default=9500, help="Number of Hindi docs to fetch")
    parser.add_argument("--hinglish-count", type=int, default=2000, help="Number of Hinglish docs to fetch")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    download_date = datetime.now(timezone.utc).isoformat()

    sources = []

    # 1. Hindi (Devanagari) - IITB English-Hindi Corpus (hi split)
    hi_path = raw_dir / "hi_iitb.jsonl.gz"
    print(f"Downloading Hindi corpus (cfilt/iitb-english-hindi) -> {hi_path}")
    hi_n = fetch_hf_rows(
        dataset="cfilt/iitb-english-hindi",
        config="default",
        split="train",
        target_count=args.hi_count,
        out_path=hi_path,
        text_field="hi",
    )
    sources.append({
        "name": "cfilt/iitb-english-hindi (hi)",
        "file": hi_path.name,
        "url": "https://huggingface.co/datasets/cfilt/iitb-english-hindi",
        "license": "CC-BY-4.0 / IITB",
        "download_date": download_date,
        "doc_count": hi_n,
        "size_bytes": hi_path.stat().st_size if hi_path.exists() else 0,
        "sha256": sha256_file(hi_path) if hi_path.exists() else "",
    })

    # 2. Hinglish (Latin script code-mixed Hindi)
    hg_path = raw_dir / "hinglish_corpus.jsonl.gz"
    print(f"Downloading Hinglish corpus -> {hg_path}")
    hg_n = fetch_hf_rows(
        dataset="Abhishekcr448/Hinglish-Everyday-Conversations-1M",
        config="default",
        split="train",
        target_count=args.hinglish_count,
        out_path=hg_path,
        text_field="input",
    )
    if hg_n == 0:
        # Fallback public Hinglish dataset
        hg_n = fetch_hf_rows(
            dataset="findnitai/english-to-hinglish",
            config="default",
            split="train",
            target_count=args.hinglish_count,
            out_path=hg_path,
            text_field="hinglish",
        )
        hg_name = "findnitai/english-to-hinglish"
        hg_url = "https://huggingface.co/datasets/findnitai/english-to-hinglish"
    else:
        hg_name = "Abhishekcr448/Hinglish-Everyday-Conversations-1M"
        hg_url = "https://huggingface.co/datasets/Abhishekcr448/Hinglish-Everyday-Conversations-1M"

    sources.append({
        "name": hg_name,
        "file": hg_path.name,
        "url": hg_url,
        "license": "Apache-2.0 / Public HuggingFace Dataset",
        "download_date": download_date,
        "doc_count": hg_n,
        "size_bytes": hg_path.stat().st_size if hg_path.exists() else 0,
        "sha256": sha256_file(hg_path) if hg_path.exists() else "",
    })

    meta_path = raw_dir / "sources.json"
    meta_path.write_text(json.dumps({"sources": sources}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Done. Total downloaded: {hi_n + hg_n} docs. Metadata -> {meta_path}")


if __name__ == "__main__":
    main()
