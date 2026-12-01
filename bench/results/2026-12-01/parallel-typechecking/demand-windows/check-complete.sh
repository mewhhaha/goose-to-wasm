#!/usr/bin/env bash
set -euo pipefail

compiler=$1
runner=$2
output=$3
shift 3
taskset -c 0-7 python3 "$runner" "$compiler" ../../../blot/compiler-goose/src/main.goose \
    ../../../stdlib measure.py "$output" --demand 1038347:1037136 --no-peers \
    --prerequisite 362578 --prerequisite 1021135 --prerequisite 1020802 \
    --no-audit --split --project --audit-wait --allow-rejected --prefix \
    --direct-edge-journal --direct-list-audit --root-action-journal \
    --reparent-build-frame --prefix-operator-types "$@"
