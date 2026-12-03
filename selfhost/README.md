# Goose in Goose

The compiler is written in Goose, including the frontend, optimization, native C and direct Wasm emission, and command-line driver. The [IR contract](IR.md) describes the stage interfaces.

## Bootstrap

From the repository root, with Python 3 and a native C compiler (Clang by default):

```sh
python3 scripts/bootstrap.py --verify
```

Bootstrap builds the checked-in C seed, uses it to compile the Goose compiler to C, and builds that compiler. Verification compares consecutive generated C outputs. The `goosew` compiler and standard library are installed in `build/bin`. `build/bootstrap/report.json` records inputs and commands. Use `--cc` to select a C compiler. Goose emission defaults to `-O2` and the C build uses `-std=gnu11 -O2 -lm -ldl -pthread`.

An optional Clang IR profile is used only when its C hash, target triple, Clang major version, C basename and base flags match, and its data checksum is valid. If the profile is missing, mismatched or fails to compile, bootstrap builds without it and records the reason. The supplied profile targets Clang 23 and `x86_64-pc-linux-gnu`; it was trained on non-timed compiler workloads and contract fixtures, excluding the timed benchmark programs.

Snapshot 85 supplies the seed and Clang 23 profile for `v2026.4-16`. It builds on `v2026.4-15` with three qualified compiler and runtime batches: native C backend & cold `g_initialize` optimizations (SIMD `g_find_any`/`g_find_pair`, memoized `cc_concrete`, `O(emittable)` indirect calls, `GS_COLD_INIT` cutting `backend_ns` by `13.8%–31.0%` and the `squid-lang` `u15` Clang `-O2` tail by `−19.8%` / `−2.50 s`), lazy `g_pool_init` virtual region mapping in `native/pools.h` (cutting `squidc --help` from `7.58 → 1.20 ms` / `6.34×`, `1,167 → 5` mapped regions, and `−6.1%` to `−15.4%` across 7 `squidc` projects), and 6-wave bottom-up multi-core parallel cold lifetime validation (`life_par_validate`, cutting `selfhost` `lifetime_ns` by `−13.0%` to `−15.6%` / wall `−6.3%` to `−6.8%`, `blot2` `−5.4%` life / `−3.5%` wall, and `squid-lang` `−2.1%` life / `−1.1%` wall, 100% bit-exact `--jobs 1 == --jobs 8`). The Linux release job trains its own profile with the packaging compiler and verifies the executable digest. [Snapshot 85 evidence](results/2026-12-03/snapshot-85/README.md)

## Development

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap
```

The development build compiles eight program units beside one runtime unit without the profile. The one unit default is the release build. The cache reuses seed C when the seed, options and staged input bytes match. With `--verify`, the resulting compiler generates fresh C for the fixed-point check on every run. Use `--source-dir` to build a separate copy of the compiler sources. Use the [snapshot 85 protocol](results/2026-12-03/snapshot-85/README.md) to freeze a seed and profile.

For local edits, `python3 scripts/bootstrap.py --reuse-toolchain build/toolchain.json` starts with the previously verified local compiler. It checks that executable against its receipt and verifies the new C fixed point before installation. [Measurements](../bench/results/2026-11-17/local-bootstrap/README.md)

Modules found through `--stdlib` are libraries: their function bodies are lexed, parsed and checked only when the program reaches them. Unused functions in user sources are still checked.

See [qualification](../tests/README.md#qualifying-a-change) for the frozen contracts and output comparison. [Open compatibility work](../docs/FEATURES.md#blot2-compatibility) · [Direct target and hosts](../docs/TARGET.md)
