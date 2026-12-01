#!/usr/bin/env bash
set -euo pipefail
runner=$1
compiler=$2
output=$3
shift 3
taskset -c 0-7 python3 "$runner" "$compiler" ../../../blot/compiler-goose/src/main.goose ../../../stdlib measure.py "$output" \
    --launch "${GOOSE_DIRECT_TEST_LAUNCH:-325635}" --split --late-receipts --inherited 363250 \
    --inherited 1487327 --inherited 446287 --inherited 441229 \
    --peer-function 96917 --peer-return-roots 96917 --replay-owner \
    --peer-function 446287 --keyed-original 449177 --keyed-index \
    --peer-wait-us 50000 --project --audit-wait --allow-rejected \
    --alias-return-receipts --alias-effect-receipts --prefix-operator-types \
    --reparent-build-frame --direct-edge-journal --direct-list-audit \
    --root-action-journal "$@"
