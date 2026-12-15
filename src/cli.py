"""Main CLI for the offline, streaming, deterministic curation pipeline."""

from __future__ import annotations

import argparse
import gzip
import json
import shutil
from collections import Counter
from pathlib import Path

from src.dedup import StreamingDeduper
from src.eval_contam import check_contamination, should_hold_out_for_eval
from src.langid import detect_lang
from src.normalize import normalize_text
from src.pii import redact_pii
from src.quality import check_quality
from src.reader import file_sha256, stream_raw_dir


def atomic_write_jsonl_gz(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as gz:
        for row in rows:
            gz.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(path)


def atomic_write_jsonl(path: Path, rows: list[dict]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp.replace(path)


def run_pipeline(raw_dir: Path, out_dir: Path, dedup_threshold: float = 0.80) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_dir = out_dir / "clean"
    if clean_dir.exists():
        shutil.rmtree(clean_dir)
    clean_dir.mkdir(parents=True, exist_ok=True)

    stats = {"total_read": 0, "malformed_skipped": 0}
    stage_counts: dict[str, Counter] = {
        "input": Counter(),
        "quality_kept": Counter(),
        "dedup_kept": Counter(),
        "final_kept": Counter(),
    }
    drop_reasons: Counter = Counter()
    pii_totals: Counter = Counter()

    deduper = StreamingDeduper(threshold=dedup_threshold)
    eval_items: list[dict] = []
    eval_counts: dict[str, int] = {"hi": 0, "hi-Latn": 0}
    kept_train: list[dict] = []
    ledger_rows: list[dict] = []

    for rec in stream_raw_dir(raw_dir, stats):
        norm = normalize_text(rec.text)
        lang = detect_lang(norm)
        stage_counts["input"][lang] += 1

        # Quality filter
        keep_q, q_reason = check_quality(norm)
        if not keep_q:
            drop_reasons[f"quality:{q_reason}"] += 1
            ledger_rows.append({
                "id": rec.doc_id,
                "status": "dropped",
                "stage": "quality",
                "reason": q_reason,
                "dup_of": "",
            })
            continue
        stage_counts["quality_kept"][lang] += 1

        # Eval holdout (before dedup/training)
        if should_hold_out_for_eval(rec.doc_id, lang, eval_counts, target_total=200):
            eval_counts[lang] = eval_counts.get(lang, 0) + 1
            eval_items.append({
                "id": rec.doc_id,
                "text": norm,
                "lang": lang,
                "source": rec.source,
            })
            ledger_rows.append({
                "id": rec.doc_id,
                "status": "dropped",
                "stage": "eval_holdout",
                "reason": "held_out_for_eval",
                "dup_of": "",
            })
            continue

        # Exact & near-duplicate detection
        is_dup, dup_reason, dup_of = deduper.check_and_add(rec.doc_id, norm)
        if is_dup:
            drop_reasons[f"dedup:{dup_reason}"] += 1
            ledger_rows.append({
                "id": rec.doc_id,
                "status": "dropped",
                "stage": "dedup",
                "reason": dup_reason,
                "dup_of": dup_of,
            })
            continue
        stage_counts["dedup_kept"][lang] += 1

        # PII redaction
        redacted_text, pii_counts = redact_pii(norm)
        for k, v in pii_counts.items():
            pii_totals[k] += v

        kept_train.append({
            "id": rec.doc_id,
            "text": redacted_text,
            "lang": lang,
            "source": rec.source,
        })
        ledger_rows.append({
            "id": rec.doc_id,
            "status": "kept",
            "stage": "clean",
            "reason": "ok",
            "dup_of": "",
        })

    # Contamination check
    contam_records, leaking_ids = check_contamination(eval_items, kept_train)
    final_train: list[dict] = []
    for doc in kept_train:
        if doc["id"] in leaking_ids:
            drop_reasons["contamination:eval_leak"] += 1
            continue
        stage_counts["final_kept"][doc["lang"]] += 1
        final_train.append(doc)

    # Update ledger for contaminated docs
    if leaking_ids:
        for row in ledger_rows:
            if row["id"] in leaking_ids and row["status"] == "kept":
                row["status"] = "dropped"
                row["stage"] = "contamination"
                row["reason"] = "eval_leak"

    # Atomic writes
    atomic_write_jsonl_gz(clean_dir / "part-00000.jsonl.gz", final_train)
    atomic_write_jsonl_gz(out_dir / "ledger.jsonl.gz", ledger_rows)
    atomic_write_jsonl(out_dir / "eval.jsonl", eval_items)
    atomic_write_jsonl(out_dir / "contamination.jsonl", contam_records)

    # Input file hashes
    input_hashes = {
        p.name: file_sha256(p)
        for p in sorted(raw_dir.iterdir())
        if p.is_file() and p.name != "sources.json"
    }
    sources_meta = []
    sources_file = raw_dir / "sources.json"
    if sources_file.exists():
        sources_meta = json.loads(sources_file.read_text(encoding="utf-8")).get("sources", [])

    manifest = {
        "sources": sources_meta,
        "input_file_hashes": input_hashes,
        "thresholds": {
            "dedup_jaccard": dedup_threshold,
            "eval_near_copy": 0.75,
            "eval_cross_script": 0.55,
        },
        "counts": {
            "total_read": stats["total_read"],
            "malformed_skipped": stats["malformed_skipped"],
            "eval_items": len(eval_items),
            "contamination_eval_affected": len(contam_records),
            "contamination_train_removed": len(leaking_ids),
            "pii_redacted": dict(pii_totals),
            "drop_reasons": dict(drop_reasons),
            "per_stage_per_lang": {k: dict(v) for k, v in stage_counts.items()},
        },
        "borderline_dedup_samples": deduper.borderline_pairs[:10],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Pipeline complete. Kept {len(final_train)} training docs, {len(eval_items)} eval items.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Flam Indic corpus curation pipeline.")
    parser.add_argument("raw_dir", type=Path, help="Input directory with raw files")
    parser.add_argument("out_dir", type=Path, help="Output directory")
    parser.add_argument("--dedup-threshold", type=float, default=0.80, help="Near-duplicate Jaccard threshold")
    args = parser.parse_args()
    run_pipeline(args.raw_dir, args.out_dir, dedup_threshold=args.dedup_threshold)


if __name__ == "__main__":
    main()
