# Run from a clean v2026.6-8 checkout with Clang 23.1.5, matching llvm-profdata,
# Python dependencies installed and a fresh destination outside the checkout.
set -eu
d=$(realpath "$1")
here=$(cd "$(dirname "$0")" && pwd)
repo=$PWD
test "$(git rev-parse HEAD)" = 946d307d255f8164ff39c0b22bab3820172539a2
mkdir "$d"
export GOOSEW_DAEMON=0
python3 scripts/bootstrap.py --verify --cc clang-23 --build-dir "$d/base-build"
cp "$d/base-build/bin/goosew" "$d/base"
git worktree add --detach "$d/nodes-src" HEAD
(
  cd "$d/nodes-src"
  git apply "$here/nodes.patch"
  python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/from-prev
  python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --preview-build build/from-prev --output build/training
  python3 selfhost/bootstrap.py --verify --cc clang-23 --seed-dir build/training/bootstrap --output-dir build/profiled
  cp build/profiled/goosew "$d/nodes"
)
git worktree remove "$d/nodes-src"
# Repeat the same training using Clang IR instrumentation in a disposable tree.
git worktree add --detach "$d/ir-src" HEAD
(
  cd "$d/ir-src"
  sed 's/-fprofile-instr-generate/-fprofile-generate/' scripts/train_bootstrap_profile.py >scripts/ir_training.py
  python3 scripts/ir_training.py --cc clang-23 --profdata llvm-profdata --output build/ir
  cp build/ir/bootstrap/profile.profdata "$d/ir.profdata"
)
# Only remove files made in the disposable checkout above.
unlink "$d/ir-src/scripts/ir_training.py"
git worktree remove "$d/ir-src"
cd "$d"
gzip -dc "$repo/bootstrap/seed.c.gz" >seed.c
clang-23 -std=gnu11 -O2 -c "$repo/selfhost/compiler_regions.c" -o regions.o
link() {
  name=$1
  shift
  clang-23 -std=gnu11 -O2 "$@" seed.c regions.o -Wl,--wrap=mmap -Wl,--wrap=madvise -lm -ldl -pthread -o "$name" \
      -Werror=profile-instr-out-of-date -Werror=profile-instr-missing -Werror=profile-instr-unprofiled
}
link ir -fprofile-use=ir.profdata
profile="-fprofile-instr-use=$repo/bootstrap/profile.profdata"
link high "$profile" -O3 -mllvm -inline-threshold=600
link thin "$profile" -mllvm -inline-threshold=75
link tight "$profile" -Os
link native "$profile" -march=native
link v3 "$profile" -march=x86-64-v3
link split "$profile" -march=native -fsplit-machine-functions
for prefix in 128 256;do
  sed "s/(512UL/(${prefix}UL/" "$repo/selfhost/compiler_regions.c" > "p$prefix.c"
  clang-23 -std=gnu11 -O2 -c "p$prefix.c" -o regions.o
  link "p$prefix" "$profile"
done
link mix256 "$profile" -march=native -fsplit-machine-functions
