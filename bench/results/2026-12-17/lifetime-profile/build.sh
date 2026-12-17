#!/usr/bin/env bash
# Run from the checkout root with a fresh work directory.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$PWD
work=$(realpath "$1")
mkdir -p "$work"
mkdir "$work/fixture" "$work/map"
tar xf bootstrap/sources.tar.gz -C "$work/map"
mv "$work/map/selfhost" "$work/map/sources"
compiler=$(realpath "$2")
(
  cd "$work/map"
  GOOSEW_DAEMON=0 "$compiler" sources/main.goose --stdlib stdlib --target native -O2 --wasm-stats ../map.json -o gen.c
  gzip -dc "$repo/bootstrap/seed.c.gz" | cmp - gen.c
)
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' stdlib native |tar xf - -C "$work/fixture"
clang-23 -std=gnu11 -O2 -Wall -Werror -fPIC -shared "$here/control.c" -ldl -o "$work/control.so"
clang-23 -std=gnu11 -O2 -Wall -Werror -fPIC -shared "$here/sample.c" -ldl -o "$work/sample.so"
clang-23 -std=gnu11 -O2 -c selfhost/compiler_regions.c -o "$work/regions.o"
build_probe() (
  name=$1
  shift
  mkdir -p "$work/$name-src"
  python3 "$here/inject.py" "$work/$name-src/seed.c" "$name"
  cd "$work/$name-src"
  # Static function keys in the Clang profile start with "seed.c:".
  clang-23 -std=gnu11 -O2 -I"$here" "$@" seed.c ../regions.o -Wl,--wrap=mmap -Wl,--wrap=madvise -lm -ldl -pthread \
      -o "../$name" -fprofile-instr-use="$repo/bootstrap/profile.profdata"
)
build_probe phases -Werror=profile-instr-out-of-date &
pid=$!
build_probe visits -DVISITS
wait "$pid"
build_probe shrink -Werror=profile-instr-out-of-date
build_probe shadow -Werror=profile-instr-out-of-date
build_probe settle -Werror=profile-instr-out-of-date
