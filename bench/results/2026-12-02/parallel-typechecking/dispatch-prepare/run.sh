#!/bin/bash
set -euo pipefail
wd=$(dirname "$(realpath "$0")")
root=/home/mewhhaha/src/goose-to-wasm/build/parallel-types
results=$root/implementation/bench/results
previous=$(cat /tmp/goose-private-links-workdir.txt)
pair=$(cat /tmp/goose-validate-cut-workdir.txt)
span=$(cat /tmp/goose-body-spans-workdir.txt)
combined=$(cat /tmp/goose-combined-workdir.txt)
name=$1
shift
source "$results/2026-12-02/parallel-typechecking/combined-compile/mirror-first.sh" "$previous/worker-mirror.txt"
export GOOSE_COMBINED_MEASURE="${GOOSE_DISPATCH_RUNNER:-$span/measure-span.py}"
export GOOSE_COMBINED_BINARY="../${wd##*/}/${GOOSE_DISPATCH_BINARY:-goosew-frontier}"
export GOOSE_EARLY_PAYLOAD_PREDICT=1 GOOSE_BODY_SPAN_APPLY=both
if [[ ${GOOSE_DISPATCH_PAIR_ONLY:-0} == 1 ]]; then
    "$combined/run" "../${wd##*/}/$name" --stream-snapshot file \
        --stream-plan "$pair/declarations-pages.txt" --pair-image touch --restore-prepare-pages full "$@"
else
    "$combined/run" "../${wd##*/}/$name" --stream-call 1035240 --stream-callee 1028544 \
        --index-encode --early-ownership --extra-alias --capture-owner-spans \
        --mapped-declarations --prepare-root-mode early --prepare-root-prefix \
        --prepare-body-roots "$results/2026-12-01/parallel-typechecking/body-root-versions/bodies.txt" \
        --prepare-copy-root --prepare-install --compose-capture-spans --three-checkpoints \
        --predict-prepare-prefix --deferred-prepare-prefix --join-plan all \
        --restore-prepare-pages seam "$@"
fi
