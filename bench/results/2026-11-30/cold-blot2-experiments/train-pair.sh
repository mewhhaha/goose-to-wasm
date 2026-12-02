#!/usr/bin/env bash
set -euo pipefail
root=$1
work=$2
cd "$work"
LLVM_PROFILE_FILE=pair-self.profraw ./trainer "$root/selfhost/main.goose" --stdlib "$root/stdlib" \
    --target wasm-direct --wasm-memory64 --wasm-max-pages 65536 --jobs 1 -O0 -o pair-training.wasm >pair-self.log 2>&1
rc=0
LLVM_PROFILE_FILE=pair-blot.profraw ./trainer "$root/build/blot2-cb1e9e15/compiler-goose/src/main.goose" \
    --stdlib "$root/build/snapshot79/stdlib-190ba2e" --target wasm-direct --wasm-memory64 --wasm-max-pages 65536 \
    --jobs 1 -O0 --library --reachable-program --expansion-node-limit 1000000 --check >pair-blot.log 2>&1 || rc=$?
[[ "$rc" -eq 1 && -s pair-blot.profraw ]]
llvm-profdata merge -weighted-input=1,pair-self.profraw -weighted-input=2,pair-blot.profraw -o pair.profdata
clang-23 -std=gnu11 -O2 -fprofile-instr-use=pair.profdata seed.c -lm -ldl -pthread -o pair-pgo >pair-pgo.log 2>&1
