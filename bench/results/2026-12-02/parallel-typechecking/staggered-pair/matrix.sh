#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 4 ]]; then
    echo 'Usage: matrix.sh COMPILER BLOT2_ENTRY STDLIB SCRATCH' >&2
    exit 2
fi

compiler=$(realpath "$1")
entry=$(realpath "$2")
stdlib=$(realpath "$3")
mkdir -p "$4"
scratch=$(realpath "$4")
study=$(realpath "$(dirname "${BASH_SOURCE[0]}")")
bench=$(dirname "$study")
reader="$bench/../../2026-12-01/parallel-typechecking/reverse-writes/write-metrics.py"
reader=$(realpath "$reader")

export GOOSE_LOWER_COW_WINDOW=1 GOOSE_LOWER_CONTINUE_COMPILE=1
run=(taskset -c 0-7 python3 "$bench/lower-body-batch/probe.py" "$compiler" "$entry" "$stdlib" "$bench/body-schedule/verification.json")
for key in 1-ir 1-wasm 4-ir 4-wasm 8-ir 8-wasm; do
    case_dir="$scratch/$key"
    mkdir -p "$case_dir/raw" "$case_dir/compact"
    flags=(--jobs "${key%-*}")
    if [[ "$key" == *-ir ]]; then flags+=(--ir); fi
    echo "Checking $key"
    GOOSE_LOWER_CAPTURE_ROOT=1 GOOSE_LOWER_CAPTURE="$case_dir/capture" \
        "${run[@]}" "$case_dir/capture.json" effects:compile-stagger "${flags[@]}"
    for id in 546908 660668; do
        python3 "$bench/member-ordered-install/plan.py" "$reader" "$case_dir/capture.$id" \
            "$case_dir/raw/transfer.$id" > "$case_dir/layout-$id.json"
        python3 "$bench/lower-predecessors/compact.py" "$case_dir/raw/transfer.$id" \
            "$case_dir/compact/transfer.$id" "$case_dir/size-$id.json"
    done
    for phase in early late; do
        worker=compile-track-lower
        if [[ "$phase" == early ]]; then worker=compile-stagger-track; fi
        "${run[@]}" "$case_dir/train-$phase.json" ordinary install --state --trace --plan "$case_dir/raw" \
            --install-at effects --install-worker "$worker" "${flags[@]}"
        python3 "$bench/compile-snapshot/plan.py" "$case_dir/$phase.txt" "$case_dir/access-$phase.json" \
            "$case_dir/train-$phase-1-install.log.gz" --granule 16
    done
    GOOSE_LOWER_STAGGER_PLAN="$case_dir/early.txt" GOOSE_LOWER_COW_PLAN="$case_dir/late.txt" \
        "${run[@]}" "$case_dir/proof.json" ordinary install:fast-wait --state --trace --require 2 \
        --install-at effects --install-worker compile-stagger-omit --plan "$case_dir/raw" \
        --compact-plan "$case_dir/compact" --wait-us 50000 "${flags[@]}"
done
