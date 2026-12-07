# Goose in Goose

The compiler is written in Goose, including the frontend, optimization, native C and direct Wasm emission, and command-line driver. The [IR contract](IR.md) describes the stage interfaces.

## Bootstrap

From the repository root, with Python 3 and a native C compiler (Clang by default):

```sh
python3 scripts/bootstrap.py --verify
```

Bootstrap builds the checked-in C seed, uses it to compile the Goose compiler to C, and builds that compiler. Verification compares consecutive generated C outputs. The `goosew` compiler and standard library are installed in `build/bin`. `build/bootstrap/report.json` records inputs and commands. Use `--cc` to select a C compiler. Goose emission defaults to `-O2` and the C build uses `-std=gnu11 -O2 -lm -ldl -pthread`.

An optional Clang IR profile is used only when its C hash, target triple, Clang major version, C basename and base flags match, and its data checksum is valid. If the profile is missing, mismatched or fails to compile, bootstrap builds without it and records the reason. The supplied profile targets Clang 23 and `x86_64-pc-linux-gnu`; it was trained on non-timed compiler workloads and contract fixtures, excluding the timed benchmark programs.

Snapshot 88 supplies the seed and Clang 23 profile for `v2026.5-3`. Building on Snapshot 87's upstream **Goose `v2026.5`** (`3fcfb2fd`) parity (`11,489 / 11,491` default conformance, `6,712 / 6,712` **100%** split-native conformance, `0` unexpected failures, `224` unit tests ok), it bundles `-O2` native & Wasm runtime parity (`63e6900`, `0f2f1ad`: loop/divmod/BCE/inlining optimizations cutting `life` `-O2` by `−43.4%` and bringing all 6 native `-O2` kernels within `0.5%–6.7%` of upstream `v2026.5`), full `11,491 / 11,491` (`0` failures) `forced0` class-keyed lifetime parity (`1926dd6`), plain upstream Goose `v2026.5` self-compilation (`8e163ba`), and `squid-lang` Wasm host ABI migration (`8396dec`). The Linux release job trains its own profile with the packaging compiler and verifies the executable digest. [Snapshot 88 evidence](results/2026-12-07/snapshot-88/README.md) · [Earlier Snapshot 87 (`v2026.5-2`)](results/2026-12-04/snapshot-87/README.md)

## Development

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap
```

The development build compiles eight program units beside one runtime unit without the profile. The one unit default is the release build. The cache reuses seed C when the seed, options and staged input bytes match. With `--verify`, the resulting compiler generates fresh C for the fixed-point check on every run. Use `--source-dir` to build a separate copy of the compiler sources. Use the [snapshot 88 protocol](results/2026-12-07/snapshot-88/README.md) to freeze a seed and profile.

For local edits, `python3 scripts/bootstrap.py --reuse-toolchain build/toolchain.json` starts with the previously verified local compiler. It checks that executable against its receipt and verifies the new C fixed point before installation. [Measurements](../bench/results/2026-11-17/local-bootstrap/README.md)

Modules found through `--stdlib` are libraries: their function bodies are lexed, parsed and checked only when the program reaches them. Unused functions in user sources are still checked.

See [qualification](../tests/README.md#qualifying-a-change) for the frozen contracts and output comparison. [Open compatibility work](../docs/FEATURES.md#squid-lang-compatibility) · [Direct target and hosts](../docs/TARGET.md)
