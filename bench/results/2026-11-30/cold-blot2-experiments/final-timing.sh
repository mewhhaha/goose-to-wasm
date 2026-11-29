#!/usr/bin/env bash
set -euo pipefail
root=$1
campaign=$2
cd "$root"
args=(--entry build/blot2-head-probe/compiler-goose/src/main.goose --source-tree build/blot2-head-probe
      --stdlib build/snapshot79/stdlib-190ba2e)
taskset -c 0-7 python3 "$campaign/measure.py" "${args[@]}" --rounds 7 --rss --no-stats --out "$campaign/final-matrix.json" \
  released=build/bin/goosew released-repeat=build/bin/goosew profile="$campaign/pair-pgo" map-profile="$campaign/map/map-pgo" \
  map-preload="$campaign/map-normal" map-thp="$campaign/map-thp" >"$campaign/final-matrix.log" 2>&1
taskset -c 0-7 python3 "$campaign/measure.py" "${args[@]}" --rounds 5 --out "$campaign/phase-matrix.json" \
  plain="$campaign/plain" phase="$campaign/phase/goosew" map="$campaign/map/goosew" phase-map="$campaign/phase-map/goosew" \
  >"$campaign/phase-matrix.log" 2>&1
taskset -c 0-7 python3 "$campaign/measure.py" "${args[@]}" --rounds 5 --opt 2 --no-stats --out "$campaign/o2.json" \
  released=build/bin/goosew map-profile="$campaign/map/map-pgo" >"$campaign/o2.log" 2>&1
taskset -c 0-7 python3 "$campaign/measure.py" --entry selfhost/main.goose --source-tree selfhost --stdlib stdlib \
  --plain --opt 2 --rounds 5 --no-stats --out "$campaign/compiler-selfhost.json" \
  released=build/bin/goosew map-profile="$campaign/map/map-pgo" >"$campaign/compiler-selfhost.log" 2>&1
taskset -c 0-7 python3 "$campaign/source-owners.py" --compiler build/bin/goosew --host build/bin/goose-wtime-aot \
  --source build/blot2-head-probe --stdlib build/snapshot79/stdlib-190ba2e --output "$campaign/root-source.json" \
  --rounds 7 >"$campaign/root-source.log" 2>&1
