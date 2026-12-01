#!/usr/bin/env bash
set -euo pipefail

compiler=$1
runner=$2
output_dir=$3
run() {
    taskset -c 0-7 python3 "$runner" "$compiler" ../../../blot/compiler-goose/src/main.goose \
        ../../../stdlib measure.py "$output_dir/$1.json" --without-baseline --survey --no-audit --split "${@:2}"
}

run complete --demand 1038347:1037136 --no-peers \
    --launch 548343 --launch 9721 --launch 9854 --launch 663100 --launch 363316 --launch 629077
run complete-prelude --demand 1038347:1037136 --no-peers \
    --prerequisite 362578 --prerequisite 1021135 --prerequisite 1020802 \
    --launch 548343 --launch 9721 --launch 9854 --launch 663100
run open --demand 1038202:1028193 --no-peers \
    --launch 548343 --launch 9721 --launch 9854 --launch 663100 --launch 363316
run build-tracked --demand 1038519:1034809 \
    --launch 363316 --launch 629077 --launch 325635 --peer-function 96917 \
    --peer-return-roots 96917 --replay-owner --peer-function 446287 \
    --keyed-original 449177 --keyed-index --peer-wait-us 50000 \
    --late-receipts --inherited 363250 --inherited 1487327 --inherited 446287 --inherited 441229
