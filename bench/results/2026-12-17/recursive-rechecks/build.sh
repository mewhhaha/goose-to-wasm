#!/usr/bin/env bash
# Run from the checkout root. The work directory holds a private source copy.
set -euo pipefail
export GOOSEW_DAEMON=0
root=$PWD
dir=$(realpath "$1")
base=$(realpath "$2")
mkdir -p "$dir"
cd "$dir"
for folder in native stdlib tests; do
  if [[ ! -e $folder ]]; then ln -s "$root/$folder"; fi
done
if [[ ! -e sources ]]; then ln -s selfhost sources; fi
"$base" sources/main.goose --stdlib stdlib --target native -O2 -o seed.c
sha256sum seed.c
# Reuse the repository's exact atomic training recipe with this preview C.
mkdir scripts bootstrap
cp "$root/scripts/train_bootstrap_profile.py" scripts/
python3 - "$root" <<'END'
import gzip, hashlib, json, sys
from pathlib import Path
src = Path("seed.c").read_bytes()
identity = json.loads((Path(sys.argv[1]) / "bootstrap/profile.json").read_text())
identity["c_sha256"] = hashlib.sha256(src).hexdigest()
Path("bootstrap/seed.c.gz").write_bytes(gzip.compress(src, mtime=0))
Path("bootstrap/profile.json").write_text(json.dumps(identity))
END
python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --output training
cmp seed.c training/seed.c
cp training/bootstrap/profile.profdata .
clang-23 -std=gnu11 -O2 -c selfhost/compiler_regions.c -o regions.o
clang-23 -std=gnu11 -O2 -fprofile-instr-use=profile.profdata -Werror=profile-instr-out-of-date \
  -Werror=profile-instr-missing -Werror=profile-instr-unprofiled seed.c regions.o \
  -Wl,--wrap=mmap -Wl,--wrap=madvise -lm -ldl -pthread -o candidate
./candidate sources/main.goose --stdlib stdlib --target native -O2 -o rebuilt.c
cmp seed.c rebuilt.c
sha256sum profile.profdata candidate
