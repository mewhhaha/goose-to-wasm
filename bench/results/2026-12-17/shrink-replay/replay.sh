#!/usr/bin/env bash
# From the repository root, use a fresh directory outside the checkout.
set -euo pipefail
export GOOSEW_DAEMON=0
here=$(cd "$(dirname "$0")" && pwd)
repo=$PWD
work=$(realpath "$1")
base=$(realpath "$2")
upstream=$(realpath "$3")
mkdir "$work"
mkdir "$work/fixture"
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' stdlib native | tar xf - -C "$work/fixture"
clang-23 -std=gnu11 -O2 -c selfhost/compiler_regions.c -o "$work/regions.o"
run_trace() (
  trace=$1
  cd "$trace"
  ln -s "$repo/native"
  ln -s "$repo/stdlib"
  "$base" selfhost/main.goose --stdlib stdlib --target native -O2 -o seed.c
  clang-23 -std=gnu11 -O0 seed.c "$work/regions.o" -Wl,--wrap=mmap -Wl,--wrap=madvise -lm -ldl -pthread -o dev
  cd "$work/fixture"
  "$trace/dev" selfhost/main.goose --stdlib stdlib -O2 --wasm-memory64 --wasm-max-pages 4194304 \
    --target wasm-direct --jobs auto --wasm-stats "$trace/stats.json" -o "$trace/out.wasm" 2>"$trace/run.log"
  echo "5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f  $trace/out.wasm" | sha256sum --check
)
mkdir "$work/trace"
cp -r selfhost "$work/trace/"
python3 "$here/probe.py" "$work/trace"
run_trace "$work/trace"
python3 "$here/analyze.py" "$work/trace/run.log" >"$work/trace.json"

# The shared harness calls its two candidates version and work.
for variant in base version work; do
  dir=$work/$variant
  mkdir "$dir"
  cp -r selfhost "$dir/"
  if [[ $variant != base ]]; then
    (cd "$dir" && git apply "$here/proof.patch")
    if [[ $variant == work ]]; then (cd "$dir" && git apply "$here/holders.patch"); fi
    "$here/../recursive-rechecks/build.sh" "$dir" "$base" >"$work/$variant-build.log"
  fi
  trace=$work/trace-$variant
  mkdir "$trace"
  cp -r "$dir/selfhost" "$trace/"
  python3 "$here/check.py" "$trace"
  run_trace "$trace"
  grep -v '^REPLAY ' "$trace/run.log" >"$trace/state.txt"
  cmp "$work/trace-base/state.txt" "$trace/state.txt"
  grep '^REPLAY validated .* bad=0 ' "$trace/run.log"
done
python3 "$here/contracts.py" "$work" "$upstream"
for mode in lifetime ungated quiet; do
  n=12
  if [[ $mode == quiet ]]; then n=6; fi
  python3 "$here/../recursive-rechecks/measure.py" "$work" "$base" "$mode" "$n" 120
done
python3 "$here/large.py" "$work" "$base"
