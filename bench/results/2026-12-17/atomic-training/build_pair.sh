#!/usr/bin/env bash
# Build both executables in the same directory with one Clang installation.
set -euo pipefail
out=$(realpath -m "${1:?pass a fresh output directory}")
cc=${CC:-clang-23}
mkdir "$out"
git show 0d350817577bf91a362ac596d408879f2908c565:bootstrap/profile.profdata > "$out/before.profdata"
cp bootstrap/profile.profdata "$out/atomic.profdata"
gzip -dc bootstrap/seed.c.gz > "$out/seed.c"
python3 - "$out" <<'PY'
import hashlib, json, sys
from pathlib import Path
out = Path(sys.argv[1])
for name, expected in {
    'seed.c': '3b0f81d32ac9de683a7fc516774fc8182b29845b55662752af3f404c23601e99',
    'before.profdata': 'cf2023b26a320cba5b9a7dfda64499770fa38b6b86dfcae9b66ef4f118f6957f',
    'atomic.profdata': json.loads(Path('bootstrap/profile.json').read_bytes())['data_sha256'],
}.items():
    if hashlib.sha256((out / name).read_bytes()).hexdigest() != expected:
        raise SystemExit(f'Unexpected {name} digest')
PY
cd "$out"
"$cc" --version
for profile in before atomic; do
    "$cc" -std=gnu11 -O2 seed.c -lm -ldl -pthread -o "$profile" \
        "-fprofile-instr-use=$profile.profdata" -Werror=profile-instr-out-of-date \
        -Werror=profile-instr-missing -Werror=profile-instr-unprofiled
done
sha256sum before atomic
