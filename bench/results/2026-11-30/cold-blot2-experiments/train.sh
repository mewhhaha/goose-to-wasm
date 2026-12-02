#!/usr/bin/env bash
set -euo pipefail
root=$1
work=$2
trainer=$3
mkdir -p "$work/profiles"
fixtures=(
  root-struct/component-readback-shrink
  root-struct/component-call-shrink
  root-struct/component-shrink
  root-struct/holder-alias-shrink
  root-struct/component-index-shrink-array
  slice-pool/extern_shrinking_reference
  temporary-values-and-copies/borrowed_shrink
  temporary-values-and-copies/caller_contents_alias
  pool-rebind/alias-pool-to-plain
)
for fixture in "${fixtures[@]}"; do
  raw="$work/profiles/${fixture//\//-}.profraw"
  rc=0
  LLVM_PROFILE_FILE="$raw" "$trainer" "$root/tests/fixtures/contracts/$fixture.goose" --stdlib "$root/stdlib" --check >>"$work/train.log" 2>&1 || rc=$?
  (( rc <= 1 )) && [[ -s "$raw" ]]
done
# This archived compiler is a distinct input. Its known grow/shrink rejection
# comes after checking its lifetime paths.
raw="$work/profiles/archived-blot.profraw"
rc=0
LLVM_PROFILE_FILE="$raw" "$trainer" "$root/build/blot2-cb1e9e15/compiler-goose/src/main.goose" \
  --stdlib "$root/build/snapshot79/stdlib-190ba2e" --target wasm-direct --wasm-memory64 --wasm-max-pages 65536 \
  --library --reachable-program --expansion-node-limit 1000000 --jobs 1 -O0 --check >>"$work/train.log" 2>&1 || rc=$?
(( rc <= 1 )) && [[ -s "$raw" ]]
weights=("-weighted-input=2,$work/shipping.profdata" "-weighted-input=4,$raw")
for file in "$work"/profiles/{root*,slice*,temporary*,pool*}.profraw; do weights+=("-weighted-input=8,$file"); done
llvm-profdata merge "${weights[@]}" -o "$work/heldout.profdata"
cd "$work"
clang-23 -std=gnu11 -O2 -fprofile-instr-use=heldout.profdata seed.c -lm -ldl -pthread -o heldout >heldout.log 2>&1 &
first=$!
clang-23 -std=gnu11 -O3 -march=x86-64-v3 -fprofile-instr-use=heldout.profdata seed.c -lm -ldl -pthread -o heldout-v3 >heldout-v3.log 2>&1 &
second=$!
clang-23 -std=gnu11 -O3 -march=x86-64-v3 -fprofile-instr-use=shipping.profdata seed.c -lm -ldl -pthread -o shipping-v3 >shipping-v3.log 2>&1
wait "$first"
wait "$second"
