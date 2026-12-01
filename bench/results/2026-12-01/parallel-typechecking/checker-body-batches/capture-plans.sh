#!/bin/bash
set -euo pipefail
ulimit -c 0
wd=$(dirname "$(realpath "$0")")
root=/home/mewhhaha/src/goose-to-wasm/build/parallel-types
report=$1
kind=$2
jobs=$3
directory=$4
mkdir -p "$directory"
reader=$report/../reverse-writes/write-metrics.py
planner=$report/../check-engine-worker-install/plan.py
for body in 969825 1005099; do
  flags=(--dump-ir)
  if [[ $kind == wasm ]]; then flags=(-o "$directory/module.$body.wasm"); fi
  GOOSE_ENGINE_LANE=1038700:1038700 GOOSE_ENGINE_LANE_TRACE=1 GOOSE_ENGINE_BATCH_FILE="$report/late-stable.txt" \
  GOOSE_ENGINE_LANE_CAPTURE="$directory/rows.$body" GOOSE_ENGINE_LANE_CAPTURE_BODY="$body" \
    taskset -c 0-7 timeout 30 "$wd/goosew-capture" "$root/blot/compiler-goose/src/main.goose" --stdlib "$root/stdlib" \
    --target wasm-direct --wasm-memory64 --wasm-max-pages 65536 --library --reachable-program --expansion-node-limit 1000000 \
    -O0 --jobs "$jobs" "${flags[@]}" 2> "$directory/module.$body.log" | sha256sum > "$directory/module.$body.stdout.sha256"
  python3 "$planner" "$reader" "$directory/rows.$body" "$directory/transfer.$body"
done
(cd "$directory" && sha256sum transfer.969825 transfer.1005099 > transfer)
