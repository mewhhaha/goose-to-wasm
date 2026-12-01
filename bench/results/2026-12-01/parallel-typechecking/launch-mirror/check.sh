#!/usr/bin/env bash
set -euo pipefail

compiler=$1
runner=$2
output=$3
shift 3
taskset -c 0-7 python3 "$runner" "$compiler" ../../../blot/compiler-goose/src/main.goose \
    ../../../stdlib measure.py "$output" --dual --expansion-ledger --freeze --root-audit \
    --root-input 9276:1020802:1020760 \
    --root-scope 4817:362578,9276:1021135,9276:1020712,9276:1020802 \
    --split-apply --spec-prefix --body-publication --pack-split "$@"
