#!/usr/bin/env bash
set -euo pipefail

RAW_DIR="${1:-raw}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

"$PYTHON_BIN" src/download_data.py "$RAW_DIR"
