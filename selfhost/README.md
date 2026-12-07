# Goose in Goose

The compiler is written in Goose, including the frontend, optimization, native C and direct Wasm emission, and command-line driver. The [IR contract](IR.md) describes the stage interfaces.

## Bootstrap

From the repository root, with Python 3 and a native C compiler (Clang by default):

```sh
python3 scripts/bootstrap.py --verify
```

Bootstrap builds the checked-in C seed, uses it to compile the Goose compiler to C, and builds that compiler. Verification compares consecutive generated C outputs. The `goosew` compiler and standard library are installed in `build/bin`. `build/bootstrap/report.json` records inputs and commands. Use `--cc` to select a C compiler. Goose emission defaults to `-O2` and the C build uses `-std=gnu11 -O2 -lm -ldl -pthread`.

An optional Clang IR profile is used only when its C hash, target triple, Clang major version, C basename and base flags match, and its data checksum is valid. If the profile is missing, mismatched or fails to compile, bootstrap builds without it and records the reason. The supplied profile targets Clang 23 and `x86_64-pc-linux-gnu`; it was trained on non-timed compiler workloads and contract fixtures, excluding the timed benchmark programs.

Snapshot 89 supplies the seed and Clang 23 profile for `v2026.5-4`. Building on Snapshot 88's upstream **Goose `v2026.5`** (`3fcfb2fd`) parity (`11,489 / 11,491` default conformance, `6,712 / 6,712` **100%** split-native conformance, `0` unexpected failures, `224` unit tests ok) and `-O2` runtime parity, it lands a **`−9,455` LOC (`−12.3%`)** selfhost cleanup (`52318f3..7832a1e`: `76,738 → 67,283` LOC — dead `check_body` removal, Native C backend cleanup cutting frozen seed C by `−19.0%`, Wasm/optimizer/checker/watch deduplication, class-only lifetimes engine converted to `root struct`, and O(1) `watch_chk_record_fn` stamps) plus portable `G_ASM_SYM` Mach-O symbol prefixing for `extern fn`/`export fn`, shrinking the profiled `goosew` binary by **`−8.3%`**. The Linux release job trains its own profile with the packaging compiler and verifies the executable digest. [Snapshot 89 evidence](results/2026-12-07/snapshot-89/README.md) · [Earlier Snapshot 88 (`v2026.5-3`)](results/2026-12-07/snapshot-88/README.md)

## Development

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap
```

The development build compiles eight program units beside one runtime unit without the profile. The one unit default is the release build. The cache reuses seed C when the seed, options and staged input bytes match. With `--verify`, the resulting compiler generates fresh C for the fixed-point check on every run. Use `--source-dir` to build a separate copy of the compiler sources. Use the [snapshot 89 protocol](results/2026-12-07/snapshot-89/README.md) to freeze a seed and profile.

For local edits, `python3 scripts/bootstrap.py --reuse-toolchain build/toolchain.json` starts with the previously verified local compiler. It checks that executable against its receipt and verifies the new C fixed point before installation. [Measurements](../bench/results/2026-11-17/local-bootstrap/README.md)

Modules found through `--stdlib` are libraries: their function bodies are lexed, parsed and checked only when the program reaches them. Unused functions in user sources are still checked.

See [qualification](../tests/README.md#qualifying-a-change) for the frozen contracts and output comparison. [Open compatibility work](../docs/FEATURES.md#squid-lang-compatibility) · [Direct target and hosts](../docs/TARGET.md)
