# DECISIONS.md — Flam Indic Training Corpus

## 1. Sources
| Source | License | Docs | Size (bytes) |
| :--- | :--- | ---: | ---: |
| `cfilt/iitb-english-hindi` (`hi`) | CC-BY-4.0 / IITB | 5,300 | 37,284 |
| `Helsinki-NLP/opus-100` (`en-hi`) | CC0 / Public HF | 4,000 | 151,747 |
| `findnitai/english-to-hinglish` | Apache-2.0 / Public HF | 2,000 | 52,893 |
| **Total** | | **11,300** | **241,924** |

## 2. Funnel (per language)
| Stage | `hi` | `hi-Latn` | `en` | `other` | Total |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Input** | 9,074 | 1,751 | 436 | 39 | 11,300 |
| **Quality Kept** | 6,546 | 1,686 | 180 | 2 | 8,414 |
| **Eval Holdout** | -140 | -45 | 0 | 0 | -185 |
| **Dedup Kept** | 3,595 | 1,637 | 144 | 2 | 5,378 |
| **Contam Removed** | -76 | -1 | 0 | 0 | -77 |
| **Final Kept** | **3,519** | **1,636** | **144** | **2** | **5,301** |

- **Drops**: 2,885 `quality:too_short_noise`, 1 `quality:garbled_encoding`, 2,795 `dedup:exact_duplicate`, 56 `dedup:near_duplicate`, 77 `contamination:eval_leak`. 1 phone number redacted (`<PHONE>`).

## 3. Near-Duplicates
- **Method**: Streaming 64-permutation MinHash LSH (16 bands × 4 rows) over 5-char shingles, verified with exact Jaccard similarity.
- **Threshold**: `0.80` (chosen by inspecting borderline pairs around 0.71–0.89).
- **Three borderline pairs**:
  1. `hi_iitb.jsonl.gz:75cafec1:162` vs `...:556` — Jaccard **0.7966** $\rightarrow$ **keep** (just below threshold, distinct clause).
  2. `hi_iitb.jsonl.gz:75cafec1:31` vs `...:584` — Jaccard **0.8333** $\rightarrow$ **drop** (near-identical template).
  3. `hi_iitb.jsonl.gz:75cafec1:128` vs `...:522` — Jaccard **0.8868** $\rightarrow$ **drop** (duplicate with minor variation).

## 4. Quality Filters & False Positives
- The `too_short_noise` rule (`len(text) < 15 and len(words) < 3`) removed 2,885 short fragments (e.g., 1–2 word UI strings in IITB/OPUS and short replies). While it deliberately preserves short proverbs and numeric tables (`>= 15` chars or `>= 3` words), very short valid 2-word Hinglish replies like `"haan bilkul"` (< 15 chars) are dropped.

## 5. Contamination
- **Method**: Held out 185 eval items (`eval.jsonl`, measuring Hindi/Hinglish language quality) before dedup/training. Checked kept training docs for exact/normalized SHA-256 matches, 5-char shingle Jaccard $\ge 0.75$, and cross-script Devanagari$\leftrightarrow$Latin transliteration Jaccard $\ge 0.55$.
- **Result**: **89** eval items had matches in training; **77** leaking training docs were removed (`contamination.jsonl`).

## 6. Reproducibility
- Raw files are immutable with SHA-256 hashes recorded in `raw/sources.json` and `out/manifest.json`.
- `run.sh` is 100% offline, uses deterministic document IDs (`<file>:<sha8>:<line_idx>`), fixed MinHash coefficients, and atomic temp-file writes. Re-running `./run.sh <raw_dir> <out_dir>` six months from now produces byte-identical output.

## 7. Scale (2 TB on Object Storage)
- **What breaks first**: In-memory `StreamingDeduper` state (`exact_seen` dict, `doc_shingles` dict, and LSH `buckets` in `src/dedup.py`) will OOM long before 2 TB. At 2 TB, we would shard by LSH band/hash prefix across workers, store shingles/hashes in an external KV store or RocksDB/Redis, and stream Parquet parts directly to/from object storage.

## 8. Wrap-up
- **Not reached (priority order)**: (1) Adding `pyarrow` Parquet output support; (2) Adding Verhoeff checksum validation for Aadhaar PII; (3) Packaging `download.sh` with all 3 sources in one unified CLI flag.
- **Time spent**: ~2 hours.
