#!/usr/bin/env bash
set -euo pipefail

if (( $# < 4 )); then
    echo 'Usage: matrix.sh COMPILER BLOT2_ENTRY STDLIB SCRATCH [CASES...]' >&2
    exit 2
fi

compiler=$(realpath "$1")
entry=$(realpath "$2")
stdlib=$(realpath "$3")
mkdir -p "$4"
scratch=$(realpath "$4")
shift 4
if (( $# == 0 )); then
    set -- 1-ir 1-wasm 4-ir 4-wasm 8-ir 8-wasm
fi
study=$(realpath "$(dirname "${BASH_SOURCE[0]}")")
bench=$(dirname "$study")
reader=$(realpath "$bench/../../2026-12-01/parallel-typechecking/reverse-writes/write-metrics.py")
run=(taskset -c 0-7 python3 "$bench/lower-body-batch/probe.py" "$compiler"
     "$entry" "$stdlib" "$bench/body-schedule/verification.json")
export GOOSE_LOWER_CONTINUE_COMPILE=1 GOOSE_LOWER_COW_WINDOW=1

for key in "$@"; do
    out="$scratch/$key"
    mkdir -p "$out/raw" "$out/compact"
    flags=(--jobs "${key%-*}")
    if [[ "$key" == *-ir ]]; then flags+=(--ir); fi
    echo "Checking $key"
    GOOSE_LOWER_CAPTURE_ROOT=1 GOOSE_LOWER_CAPTURE="$out/capture" \
        "${run[@]}" "$out/capture.json" effects:compile-stagger-shared --trace "${flags[@]}"
    for id in 546908 660668; do
        python3 "$bench/member-ordered-install/plan.py" "$reader" "$out/capture.$id" \
            "$out/raw/transfer.$id" > "$out/layout-$id.json"
        python3 "$bench/lower-predecessors/compact.py" "$out/raw/transfer.$id" \
            "$out/compact/transfer.$id" "$out/size-$id.json"
    done
    opts=(--install-at effects --plan "$out/raw" --compact-plan "$out/compact" --wait-us 50000)
    "${run[@]}" "$out/train.json" ordinary install --state --trace --install-worker compile-stagger-shared-track \
        "${opts[@]}" "${flags[@]}"
    trace="$out/train-1-install.log.gz"
    python3 "$bench/compile-snapshot/plan.py" "$out/all-tables.txt" "$out/access.json" "$trace" --granule 16
    awk '$1 != 4' "$out/all-tables.txt" > "$out/other-tables.txt"
    GOOSE_LOWER_NODE_LAYOUT=1 \
        "${run[@]}" "$out/geometry.json" ordinary install:fast-wait --install-worker compile-stagger-shared-omit-pmd \
        "${opts[@]}" "${flags[@]}"
    alignment=$(python3 - "$out/geometry.json" <<'PY'
import json
from pathlib import Path
import sys
results = json.loads(Path(sys.argv[1]).read_text())
print(results['rows'][1]['snapshot']['node_layout']['early']['alignment'])
PY
)
    python3 "$bench/whole-node-pages/plan.py" "$trace" "$out/nodes-64.txt" "$out/nodes-64.json" \
        --alignment "$alignment" --max-reads 64
    GOOSE_LOWER_STAGGER_PLAN="$out/other-tables.txt" GOOSE_LOWER_EARLY_NODE_PLAN="$out/nodes-64.txt" \
        "${run[@]}" "$out/proof.json" ordinary install:fast-wait --state --trace --require 2 \
        --install-worker compile-stagger-shared-omit-pmd "${opts[@]}" "${flags[@]}"
done
