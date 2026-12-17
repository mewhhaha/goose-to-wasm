#!/usr/bin/env bash
# Build the archived release executables and optional controls in fresh directories.
set -euo pipefail
export GOOSEW_DAEMON=0
work=$(realpath -m "${1:?pass a fresh build directory}")
mkdir "$work"
cd "$(git rev-parse --show-toplevel)"
cat > "$work/atomic-clang" <<'WRAPPER'
#!/usr/bin/env bash
exec clang-23 -fprofile-update=atomic "$@"
WRAPPER
chmod +x "$work/atomic-clang"

for i in 4 5 6; do
    mkdir "$work/$i"
    git archive "v2026.6-$i" 'selfhost/*.goose' stdlib native tests/fixtures/contracts \
        scripts/train_bootstrap_profile.py bootstrap | tar xf - -C "$work/$i"
    (
        cd "$work/$i"
        gzip -dc bootstrap/seed.c.gz > seed.c
        cp bootstrap/profile.profdata .
        flags=(-std=gnu11 -O2 seed.c -lm -ldl -pthread)
        strict=(-Werror=profile-instr-out-of-date -Werror=profile-instr-missing -Werror=profile-instr-unprofiled)
        clang-23 "${flags[@]}" -o goosew -fprofile-instr-use=profile.profdata "${strict[@]}"
        if [[ "$i" == 4 || "${2:-}" != --controls ]]; then exit 0; fi

        clang-23 "${flags[@]}" -o plain
        # The only serial change is the job count in the trainer invocation.
        sed "s/source, '--stdlib', 'stdlib', \*flags/source, '--stdlib', 'stdlib', '--jobs', '1', *flags/" \
            scripts/train_bootstrap_profile.py > scripts/serial.py
        grep -q "'--jobs', '1'" scripts/serial.py
        python3 scripts/serial.py --cc clang-23 --profdata llvm-profdata --output training
        clang-23 "${flags[@]}" -o serial -fprofile-instr-use=training/bootstrap/profile.profdata "${strict[@]}"
        python3 scripts/train_bootstrap_profile.py --cc "$work/atomic-clang" --profdata llvm-profdata --output atomic-training
        clang-23 "${flags[@]}" -o atomic -fprofile-instr-use=atomic-training/bootstrap/profile.profdata "${strict[@]}"
    )
done
