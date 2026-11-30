#!/usr/bin/env bash
set -euo pipefail
compiler=$1
entry=$2
stdlib=$3
output=$4
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
ulimit -c 0
for jobs in 1 2; do
  env GOOSE_DELTA_CALLS=0 GOOSE_NATIVE_MEASURE_SPAN=9603:9854 \
      GOOSE_LEASE_LOOKAHEAD=9603:9854:660668 GOOSE_NATIVE_OWNERSHIP=1 \
      GOOSE_NATIVE_PUBLICATION=1 GOOSE_NATIVE_GRANULE=4 GOOSE_NATIVE_NODE_MERGE=1 \
      GOOSE_NATIVE_STATE_FAST=1 GOOSE_NATIVE_TRACE_DIRECT=1 GOOSE_NATIVE_STATE=install \
      GOOSE_NATIVE_SPLIT_PREFIX=parse GOOSE_NATIVE_WORKER_PARSE_JOBS="$jobs" \
      "$compiler" "$entry" --stdlib "$stdlib" --target wasm-direct \
      --wasm-memory64 --wasm-max-pages 65536 --library --reachable-program \
      --expansion-node-limit 1000000 -O0 --jobs 8 -o "$work/output.wasm" 2>"$work/rejection"
  printf 'Worker parser jobs %s\n' "$jobs"
  rg '^NATIVE_SPLIT( |_FIELD_MISMATCH|_SHAPE_MISMATCH)|^NATIVE_WORKER_REJECTED|^LIVE_STATE_INSTALLED' "$work/rejection"
  digest=$(sha256sum "$work/output.wasm" | cut -d ' ' -f 1)
  test "$digest" = 07cec808766d873b747e9e01d15ced1e1575a1115494400f53d1b14b92cf92fa
  printf '%s\n' "$digest"
  rg 'warning:' "$work/rejection"
done > "$output"
