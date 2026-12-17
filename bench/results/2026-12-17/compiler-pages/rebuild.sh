#!/usr/bin/env bash
# Run from the repository root with Clang 23 and llvm-profdata on PATH.
set -euo pipefail
export GOOSEW_DAEMON=0
dir=$(realpath "$(dirname "$0")")
out=$(realpath -m "${1:?pass a fresh output directory}")
mkdir "$out"
python3 scripts/bootstrap.py --verify --cc clang-23 --build-dir "$out/current"
cp "$out/current/bin/goosew" "$out/production"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
git archive 9e480f6ddd2fcd5c683804dcc1f6b5230fbbb066 bootstrap selfhost/bootstrap.py \
    'selfhost/*.goose' native stdlib scripts tests/fixtures | tar -xf - -C "$stage"
cd "$stage"
python3 scripts/bootstrap.py --verify --cc clang-23 --build-dir build/stable --cache-dir build/cache
cp build/stable/bin/goosew "$out/stable"
patch -p1 < "$dir/deferred.patch"
python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/preview --cache-dir build/cache
python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata \
    --preview-build build/preview --output build/training
python3 scripts/bootstrap.py --verify --cc clang-23 --build-dir build/deferred --seed-dir build/training/bootstrap
cp build/deferred/bin/goosew "$out/marks"
cd "$out"
sha256sum stable production marks
