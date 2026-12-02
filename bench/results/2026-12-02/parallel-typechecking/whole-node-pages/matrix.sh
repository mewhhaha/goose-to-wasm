#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 5 ]]; then
    echo 'Usage: matrix.sh COMPILER BLOT2_ENTRY STDLIB STAGGERED_MATRIX SCRATCH' >&2
    exit 2
fi

compiler=$(realpath "$1")
entry=$(realpath "$2")
stdlib=$(realpath "$3")
previous=$(realpath "$4")
mkdir -p "$5"
scratch=$(realpath "$5")
study=$(realpath "$(dirname "${BASH_SOURCE[0]}")")
bench=$(dirname "$study")

export GOOSE_LOWER_COW_WINDOW=1 GOOSE_LOWER_CONTINUE_COMPILE=1 GOOSE_LOWER_NODE_LAYOUT=1
run=(taskset -c 0-7 python3 "$bench/lower-body-batch/probe.py" "$compiler" "$entry" "$stdlib" "$bench/body-schedule/verification.json")
for key in 1-ir 1-wasm 4-ir 4-wasm 8-ir 8-wasm; do
    case_dir="$scratch/$key"
    prior="$previous/$key"
    mkdir -p "$case_dir"
    flags=(--jobs "${key%-*}")
    if [[ "$key" == *-ir ]]; then flags+=(--ir); fi
    for cut in early late; do
        awk '$1 != 4' "$prior/$cut.txt" > "$case_dir/$cut-other-tables.txt"
    done
    export GOOSE_LOWER_STAGGER_PLAN="$case_dir/early-other-tables.txt" GOOSE_LOWER_COW_PLAN="$case_dir/late-other-tables.txt"
    opts=(--install-at effects --plan "$prior/raw" --compact-plan "$prior/compact" --wait-us 50000 --state --require 2)
    echo "Checking $key"
    "${run[@]}" "$case_dir/geometry.json" ordinary install:fast-wait --install-worker compile-stagger-omit "${opts[@]}" "${flags[@]}"
    for cut in early late; do
        alignment=$(python3 - "$case_dir/geometry.json" "$cut" <<'PY'
import json,sys
from pathlib import Path
rows=json.loads(Path(sys.argv[1]).read_text())['rows']
print(rows[1]['snapshot']['node_layout'][sys.argv[2]]['alignment'])
PY
)
        python3 "$study/plan.py" "$prior/train-$cut-1-install.log.gz" "$case_dir/$cut.txt" \
            "$case_dir/$cut.json" --alignment "$alignment" --max-reads 64
    done
    GOOSE_LOWER_EARLY_NODE_PLAN="$case_dir/early.txt" GOOSE_LOWER_LATE_NODE_PLAN="$case_dir/late.txt" \
        "${run[@]}" "$case_dir/proof.json" ordinary install:fast-wait --install-worker compile-stagger-omit-pmd "${opts[@]}" "${flags[@]}"
done
