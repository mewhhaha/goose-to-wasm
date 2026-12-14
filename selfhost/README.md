# Goose in Goose

The compiler is written in Goose, including the frontend, optimization, native C and direct Wasm emission, and command-line driver. The [IR contract](IR.md) describes the stage interfaces.

## Bootstrap

From the repository root, with Python 3 and a native C compiler (Clang by default):

```sh
python3 scripts/bootstrap.py --verify
```

Bootstrap builds the checked-in C seed, uses it to compile the Goose compiler to C, and builds that compiler. Verification compares consecutive generated C outputs. The `goosew` compiler and standard library are installed in `build/bin`. `build/bootstrap/report.json` records inputs and commands. Use `--cc` to select a C compiler. Goose emission defaults to `-O2` and the C build uses `-std=gnu11 -O2 -lm -ldl -pthread`.

An optional Clang IR profile is used only when its C hash, target triple, Clang major version, C basename and base flags match, and its data checksum is valid. If the profile is missing, mismatched or fails to compile, bootstrap builds without it and records the reason. The supplied profile targets Clang 23 and `x86_64-pc-linux-gnu`; it was trained on non-timed compiler workloads and contract fixtures, excluding the timed benchmark programs.

Snapshot 93 supplies the seed and Clang 23 profile for `v2026.6-4`. It adds dual independent native thread pools (`g_cpools[2]`), 16-core `--jobs auto`, speculative overlap across Direct Wasm, `--target c`, `aot-x64`, and `aot-aarch64`, deferred validation with zero-copy source/token borrowing (`-32 to -50 MiB` peak RSS), optimizer inline call templates, resident `-O2` `--watch`/`--daemon` sessions, and multi-worker work-stealing portable Wasm64 streaming emission (`--slim` `4.79 MB`, cutting profiled self-builds to `0.269 s` / `967×` Direct Wasm64, `0.555 s` / `470×` native x64 via in-process `wtime-aot`, and `0.493 s` cold FastCompile `--jobs auto`) while keeping full upstream **Goose `v2026.6`** (`052dc6ff`) parity (`11,717 / 11,719` default conformance, `6,940 / 6,940` split-native, `4,773 / 4,779` memory64, `0` unexpected, `254` unit tests ok, `10/10` `host/rust` ok). The Linux release job trains its own profile with the packaging compiler and verifies the executable digest. [Snapshot 93 evidence](results/2026-12-14/snapshot-93/README.md) · [Earlier Snapshot 92 (`v2026.6-3`)](results/2026-12-14/snapshot-92/README.md)

## Development

The [experimental native compiler](aot-jobs/README.md) overlaps lifetime checking and Linux x64 code generation through wtime-aot in a single process.

The [optional Wasm compiler](wasm-jobs/README.md) supports up to six concurrent jobs (`Emit-0` plus up to four work-stealing streaming workers) and `--slim` Wasm-only images through ordinary Goose threads on wtime-aot and V8. The guide covers building the compiler, selecting jobs and verifying output against native `goosew`.

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap
```

The development build compiles eight program units beside one runtime unit without the profile. The one unit default is the release build. The cache reuses seed C when the seed, options and staged input bytes match. With `--verify`, the resulting compiler generates fresh C for the fixed-point check on every run. Use `--source-dir` to build a separate copy of the compiler sources. Use the [snapshot 93 protocol](results/2026-12-14/snapshot-93/README.md) to freeze a seed and profile.

For local edits, `python3 scripts/bootstrap.py --reuse-toolchain build/toolchain.json` starts with the previously verified local compiler. It checks that executable against its receipt and verifies the new C fixed point before installation. [Measurements](../bench/results/2026-11-17/local-bootstrap/README.md)

Modules found through `--stdlib` are libraries: their function bodies are lexed, parsed and checked only when the program reaches them. Unused functions in user sources are still checked.

See [qualification](../tests/README.md#qualifying-a-change) for the frozen contracts and output comparison. [Open compatibility work](../docs/FEATURES.md#squid-lang-compatibility) · [Direct target and hosts](../docs/TARGET.md)
