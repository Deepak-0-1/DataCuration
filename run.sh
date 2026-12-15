#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: ./run.sh <raw_dir> <out_dir>" >&2
  exit 1
fi

RAW_DIR="$1"
OUT_DIR="$2"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

PYTHONPATH=. "$PYTHON_BIN" -m src.cli "$RAW_DIR" "$OUT_DIR"
