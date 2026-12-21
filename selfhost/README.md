# Goose in Goose

The compiler is written in Goose, including the frontend, optimization, native C and direct Wasm emission, and command-line driver. The [IR contract](IR.md) describes the stage interfaces.

## Bootstrap

From the repository root, with Python 3 and a native C compiler (Clang by default):

```sh
python3 scripts/bootstrap.py --verify
```

Bootstrap builds the checked-in C seed, uses it to compile the Goose compiler to C, and builds that compiler. Verification compares consecutive generated C outputs. The `goosew` compiler and standard library are installed in `build/bin`. `build/bootstrap/report.json` records inputs and commands. Use `--cc` to select a C compiler. Goose emission defaults to `-O2` and the C build uses `-std=gnu11 -O2 -lm -ldl -pthread`.

An optional Clang IR profile is used only when its C hash, target triple, Clang major version, C basename and base flags match, and its data checksum is valid. If the profile is missing, mismatched or fails to compile, bootstrap builds without it and records the reason. The supplied profile targets Clang 23 and `x86_64-pc-linux-gnu`; it was trained on non-timed compiler workloads and contract fixtures, excluding the timed benchmark programs.

[Snapshot 102](results/2026-12-21/snapshot-102/README.md) supplies the seed and Clang 23 profile for `v2026.6-13`. Linux packaging trains a fresh profile with atomic counters. Single-unit builds for GNU/Linux x86-64 link the [compiler region policy](compiler_regions.c). It asks Linux for transparent huge pages after a 512 KiB prefix in default-sized regions. Set `GOOSEW_HUGE_PAGES=0` to opt out when memory is tight. See the [paired measurements](../bench/results/2026-12-17/compiler-pages/README.md).

## Profile-guided Wasm64 data regions

For a portable compiler that can rebuild this source tree in Node, run the experimental builder after native bootstrap. It needs Python with the pinned Wasmtime package and a memory64-capable Node installation.

```sh
.venv/bin/python scripts/build_profiled_wasm.py
node scripts/run_wasm.mjs build/goosew-profiled.wasm -- examples/squares.goose --stdlib stdlib -O2 -o build/squares.wasm
```

The builder uses Wasmtime to run a compiler with a large virtual address range and measure each data region’s peak use. It allocates more space to busy regions within a 2 GiB limit, then verifies a full self-build on Node against the native compiler before replacing the output. The memory limit describes linear address space, not resident memory.

The layout is specific to the self-build. Programs with different allocation patterns may exhaust other regions. Increase the limit with `--pages 65536` (4 GiB) if needed. Rebuild the profile when changing the compiler. See the [capacity experiments](../bench/results/2026-12-16/throughput/README.md#wasm64-data-regions).

## Development

The [experimental native compiler](aot-jobs/README.md) overlaps lifetime checking and Linux x64 code generation through wtime-aot in a single process.

The [optional Wasm compiler](wasm-jobs/README.md) supports up to six concurrent jobs (`Emit-0` plus up to four work-stealing streaming workers) and `--slim` Wasm-only images through ordinary Goose threads on wtime-aot and V8. The guide covers building the compiler, selecting jobs and verifying output against native `goosew`.

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap
```

The development build compiles eight program units beside one runtime unit without the profile. The one unit default is the release build. The cache reuses seed C when the seed, options and staged input bytes match. With `--verify`, the resulting compiler generates fresh C for the fixed-point check on every run. Use `--source-dir` to build a separate copy of the compiler sources. Use the [Snapshot 102 procedure](results/2026-12-21/snapshot-102/README.md#bootstrap) to freeze a seed and profile.

For local edits, `python3 scripts/bootstrap.py --reuse-toolchain build/toolchain.json` starts with the previously verified local compiler. It checks that executable against its receipt and verifies the new C fixed point before installation. [Measurements](../bench/results/2026-11-17/local-bootstrap/README.md)

Modules found through `--stdlib` are libraries: their function bodies are lexed, parsed and checked only when the program reaches them. Unused functions in user sources are still checked.

See [qualification](../tests/README.md#qualifying-a-change) for the frozen contracts and output comparison. [Open compatibility work](../docs/FEATURES.md#squid-lang-compatibility) · [Direct target and hosts](../docs/TARGET.md)
