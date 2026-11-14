#!/usr/bin/env bash
# W16: A/B bit-equality across two code versions.
#
#   bash scripts/w16_equal.sh <baseline_repo_dir> <candidate_repo_dir> [ticks]
#
# Each side runs scripts/perf_equal.py in its own tree (its own thermobox/),
# dumps the full state hash at every checkpoint, and the two dumps are compared.
# Exit code 0 = bit-identical.
set -u
BASE=${1:?baseline repo dir}
CAND=${2:?candidate repo dir}
TICKS=${3:-300}
PY=${PY:-venv/Scripts/python.exe}
HERE=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:-$HERE/docs/night_1114}

unset PYTHONPATH PYTHONHOME
export PYTHONIOENCODING=utf-8
export NUMBA_CACHE_DIR="$HERE/.numba_cache"

run() {  # $1 = repo dir, $2 = dump path
  ( cd "$1" && PYTHONPATH="$1" "$PY" "$HERE/scripts/perf_equal.py" \
      --ticks "$TICKS" --every 50 --dump "$2" )
}

run "$BASE" "$OUT/W16_equal_before.json"
run "$CAND" "$OUT/W16_equal_after.json"

PYTHONPATH="$HERE" "$PY" "$HERE/scripts/perf_equal.py" \
  --compare "$OUT/W16_equal_before.json" "$OUT/W16_equal_after.json" \
  --out "$OUT/W16_equal_compare.json"
