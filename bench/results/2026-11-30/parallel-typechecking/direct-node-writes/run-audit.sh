#!/usr/bin/env bash
set -euo pipefail
compiler=$1
entry=$2
stdlib=$3
out=$4
journal=$5
shift 5
ulimit -c 0
env GOOSE_DELTA_CALLS=0 GOOSE_NATIVE_MEASURE_SPAN=9603:9854 \
    GOOSE_LEASE_LOOKAHEAD=9603:9854:660668 GOOSE_NATIVE_OWNERSHIP=1 \
    GOOSE_NATIVE_PUBLICATION=1 GOOSE_NATIVE_GRANULE=4 GOOSE_NATIVE_NODE_MERGE=1 \
    GOOSE_NATIVE_STATE_FAST=1 GOOSE_NATIVE_TRACE_DIRECT=1 GOOSE_NATIVE_STATE=trial \
    GOOSE_NATIVE_NODE_JOURNAL="$journal" "$@" \
    "$compiler" "$entry" --stdlib "$stdlib" --target wasm-direct \
    --wasm-memory64 --wasm-max-pages 65536 --library --reachable-program \
    --expansion-node-limit 1000000 -O0 --jobs 8 -o "$out.wasm" 2>"$out.log"
rg 'NATIVE_JOURNAL|NATIVE_NODE_JOURNAL|NATIVE_NODE_OVERLAY|NATIVE_PACKET|LIVE_STATE_VERIFIED|LIVE_NODE_VERIFIED|NATIVE_WORKER_REJECTED' "$out.log"
sha256sum "$out.wasm"
