#!/usr/bin/env bash
set -euo pipefail

reports=$(cd -- "$(dirname -- "$0")/.." && pwd)
base=$1
capture=$2
out=$3
mkdir -p "$out"
transfer=$reports/late-cli-transfer
core=$reports/late-cli-core
python3 "$transfer/layout.py" "$capture" "$out/late-cli-layout.h"
python3 "$transfer/layout.py" "$capture" "$out/late-cli-layout-raw.h" --raw
python3 "$transfer/transfer.py" "$base" "$transfer/transfer.c" "$out/transfer.c"
python3 "$transfer/compact.py" "$out/transfer.c" "$out/late-cli-layout.h" "$out/compact.c"
python3 "$transfer/raw.py" "$out/compact.c" "$out/raw.c"
python3 "$reports/late-cli-early-start/early.py" "$out/raw.c" "$out/early.c"
python3 "$core/layout.py" "$capture" "$out/late-cli-core-layout.h"
python3 "$core/index-layout.py" "$capture" "$out/late-cli-install-layout.h"
python3 "$core/build.py" "$out/early.c" "$out/core.c"
python3 "$core/install.py" "$out/core.c" "$out/install.c"
