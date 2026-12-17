#!/usr/bin/env bash
# Run from the repository root with a new destination and a Snapshot 97 compiler.
set -euo pipefail
export GOOSEW_DAEMON=0
here=$(cd "$(dirname "$0")" && pwd)
repo=$PWD
work=$(realpath "$1")
base=$(realpath "$2")
mkdir "$work"
mkdir "$work/fixture"
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' stdlib native | tar xf - -C "$work/fixture"
clang-23 -std=gnu11 -O2 -c selfhost/compiler_regions.c -o "$work/regions.o"
for variant in base version work; do
  dir=$work/$variant
  mkdir "$dir"
  cp -r selfhost "$dir/"
  if [[ $variant != base ]]; then
    (cd "$dir" && git apply "$here/version.patch")
    if [[ $variant == work ]]; then (cd "$dir" && git apply "$here/work.patch"); fi
    "$here/build.sh" "$dir" "$base" >"$work/$variant-build.log"
    python3 "$here/../snapshot-97/stress.py" "$base" "$dir/candidate" >"$work/stress-$variant.log"
  fi
done
for variant in base version work queue; do
  src=$variant
  if [[ $variant == queue ]]; then src=work; fi
  trace=$work/trace-$variant
  mkdir "$trace"
  cp -r "$work/$src/selfhost" "$trace/"
  python3 "$here/instrument.py" "$trace"
  if [[ $variant == queue ]]; then python3 "$here/queue.py" "$trace"; fi
  (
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
done
python3 "$here/contracts.py" "$work"
python3 "$here/measure.py" "$work" "$base" lifetime 12
python3 "$here/measure.py" "$work" "$base" ungated 12
python3 "$here/measure.py" "$work" "$base" quiet 6 120
