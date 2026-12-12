# Goose in Goose

The compiler is written in Goose, including the frontend, optimization, native C and direct Wasm emission, and command-line driver. The [IR contract](IR.md) describes the stage interfaces.

## Bootstrap

From the repository root, with Python 3 and a native C compiler (Clang by default):

```sh
python3 scripts/bootstrap.py --verify
```

Bootstrap builds the checked-in C seed, uses it to compile the Goose compiler to C, and builds that compiler. Verification compares consecutive generated C outputs. The `goosew` compiler and standard library are installed in `build/bin`. `build/bootstrap/report.json` records inputs and commands. Use `--cc` to select a C compiler. Goose emission defaults to `-O2` and the C build uses `-std=gnu11 -O2 -lm -ldl -pthread`.

An optional Clang IR profile is used only when its C hash, target triple, Clang major version, C basename and base flags match, and its data checksum is valid. If the profile is missing, mismatched or fails to compile, bootstrap builds without it and records the reason. The supplied profile targets Clang 23 and `x86_64-pc-linux-gnu`; it was trained on non-timed compiler workloads and contract fixtures, excluding the timed benchmark programs.

Snapshot 91 supplies the seed and Clang 23 profile for `v2026.6-2`. It upgrades Node (`scripts/run_wasm.mjs`) and browser (`host/web`) multi-instance Direct Wasm threading with automatic `SharedArrayBuffer` queue transport and bidirectional zero-copy `ArrayBuffer` transferables on the exact same `.wasm` binaries (`queue_pipeline` 4t `123.0 → 70.2 ms` default / `82.6 ms` `--no-liftoff`, ~`750k pkt/s` steady state), keeps full upstream **Goose `v2026.6`** (`052dc6ff`) parity (`11,717 / 11,719` default conformance, `4,773 / 4,779` memory64, `0` unexpected, `10,721` equivalence rows with `0` diffs vs `v2026.6-1`, `244` unit tests ok, `36/36` `upstream/threads/*` across SAB/transferable/spill modes), and refreshes the threading and CLI documentation. The Linux release job trains its own profile with the packaging compiler and verifies the executable digest. [Snapshot 91 evidence](results/2026-12-08/snapshot-91/README.md) · [Earlier Snapshot 90 (`v2026.6-1`)](results/2026-12-08/snapshot-90/README.md)

## Development

The [experimental native compiler](aot-jobs/README.md) overlaps lifetime checking and Linux x64 code generation through wtime-aot in a single process.

The [optional Wasm compiler](wasm-jobs/README.md) supports up to two concurrent jobs through ordinary Goose threads on wtime-aot and V8. The guide covers building the compiler, selecting jobs and verifying output against native `goosew`.

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap
```

The development build compiles eight program units beside one runtime unit without the profile. The one unit default is the release build. The cache reuses seed C when the seed, options and staged input bytes match. With `--verify`, the resulting compiler generates fresh C for the fixed-point check on every run. Use `--source-dir` to build a separate copy of the compiler sources. Use the [snapshot 91 protocol](results/2026-12-08/snapshot-91/README.md) to freeze a seed and profile.

For local edits, `python3 scripts/bootstrap.py --reuse-toolchain build/toolchain.json` starts with the previously verified local compiler. It checks that executable against its receipt and verifies the new C fixed point before installation. [Measurements](../bench/results/2026-11-17/local-bootstrap/README.md)

Modules found through `--stdlib` are libraries: their function bodies are lexed, parsed and checked only when the program reaches them. Unused functions in user sources are still checked.

See [qualification](../tests/README.md#qualifying-a-change) for the frozen contracts and output comparison. [Open compatibility work](../docs/FEATURES.md#squid-lang-compatibility) · [Direct target and hosts](../docs/TARGET.md)
