# Native C Compile-Time Breakthrough (`2026-12-04`)

## Summary

Targeted `clang-23 -ftime-report` profiling of `v2026.5-1` on `146.7k`-LOC `squid-lang` (`9fe2ce13`) showed that at `-O0`, `AlwaysInlinerPass` (`23.6%–25.9%`) and `X86 DAG->DAG Instruction Selection` (`29.1%–30.1%`) dominated compile time while a single `1,013 KB` (`27,186`-line) `g_initialize()` in `u15` ran `2.5×` slower than every other unit (`11.27 s` wall on 16u `-O0`), and at `-O2`, ~`450,000` trivial `g_ref`/`g_ptr`/`g_owner` function calls, element-by-element constant array tables (e.g. `format_flt`'s 1,392-element `u64` table), redundant empty `[]` global initializers, and unbalanced mega-function unit assignment inflated both wall and CPU time.

Four low-risk changes across [`native/storage.h`](../../../native/storage.h) and [`selfhost/codegen_c.goose`](../../../selfhost/codegen_c.goose) address all four bottlenecks with **0 non-native equivalence diffs** and **0 `-O2` runtime regression**:

1. **`GS_INLINE → inline` under `!defined(__OPTIMIZE__)` + zero-call `g_ref`/`g_ptr`/`g_owner` macros (`native/storage.h`):** Without modifying verbatim upstream `native/runtime/runtime.h`, redefines `GS_INLINE` to plain `inline` only at `-O0`, converts `g_ref`/`g_ptr`/`g_owner` to 1-line C macros (eliminating ~450k call sites), and guards `g_offset`'s `__builtin_object_size` provenance path under `#ifdef __OPTIMIZE__`.
2. **Constant scalar array literals as `static const` + `memcpy` (`selfhost/codegen_c.goose`):** In `cc_array`, arrays of `>= 4` compile-time integer, `bool`, or finite `f64` constants emit `static const ... g_ca<n>[N] = { ... }; memcpy(..., g_ca<n>, sizeof(g_ca<n>));` (matching Direct Wasm's data-segment lowering) instead of per-element `g_store_N(g_element(...))` statements.
3. **Skip redundant empty `[]` global initializers + chunk `g_initialize()` across `G_UNITS` (`selfhost/codegen_c.goose`):** Skips redundant `g_reserve(0)`/`g_set_len(0)`/`g_map` blocks for global `T[>..]` / `T[>..<]` arrays already initialized to empty by `g_init_<ty>`, and splits global initializers `>= 24 KB` into `GS_COLD_INIT G_FN void g_init_chunk_<i>(int64_t g_base)` functions spread evenly across slices `0..G_SLICES-1`.
4. **Capped compile-cost weighted unit assignment (`cc_number_units` in `selfhost/codegen_c.goose`):** Weights program functions by `sz + 512 + sz * min(sz, 262144) / 524288` (at midpoint cumulative cost) so mega-functions get fewer neighbor functions while preserving exact source-order `G_LOCAL` static linkage.

## Environment & Pinned Inputs

| Item | Identity |
|---|---|
| Host | AMD Ryzen 7 7800X3D (8C/16T), Linux, `/usr/bin/clang-23` (`clang version 23.1.5`) |
| Baseline (`v2026.5-1`, unprofiled) | Single-TU unprofiled `clang-23 -std=gnu11 -O2` from `bootstrap/seed.c.gz`, binary SHA-256 `3cd6b37bf2a406e2…` |
| Candidate (Batch 5, unprofiled) | Qualified single-TU unprofiled `clang-23 -std=gnu11 -O2` (`fixed_point: true`, `profile_used: false`), binary SHA-256 `b62359235de191e7…` |
| Workloads | Frozen read-only `squid-lang` `9fe2ce135ffd` (`146.7k` LOC, `--header`), frozen `blot2-head-probe` (`79.0k` LOC, `--header`), `selfhost/main.goose` (`73.5k` LOC, `--target c`), `examples/sorting.goose` (`-O2` runtime on CPU 7). Raw data: [`results.json`](results.json). |

## Downstream `clang-23` Build Results (3 Alternating Paired Rounds, Median)

All candidate C outputs verified **100% SHA-256 bit-identical** between `--jobs 1` and `--jobs 8`.

| Configuration | Baseline Wall | Candidate Wall | Wall Δ | Baseline CPU | Candidate CPU | CPU Δ |
|---|---:|---:|---:|---:|---:|---:|
| **`squid-lang` `-O0` 16u** | `11.27 s` | **`3.01 s`** | **`−73.3%` (`3.74×`)** | `110.47 s` | **`45.29 s`** | **`−59.0%`** |
| **`squid-lang` `-O0` 8u** | `13.72 s` | **`4.24 s`** | **`−69.1%` (`3.24×`)** | `71.75 s` | **`32.59 s`** | **`−54.6%`** |
| **`blot2-head` `-O0` 8u** | `7.64 s` | **`2.60 s`** | **`−65.9%` (`2.94×`)** | `54.35 s` | **`19.55 s`** | **`−64.0%`** |
| **`selfhost` `-O0` 8u** | `5.56 s` | **`1.53 s`** | **`−72.4%` (`3.63×`)** | `36.16 s` | **`11.29 s`** | **`−68.8%`** |
| **`squid-lang` `-O2` 8u** | `19.25 s` | **`16.90 s`** | **`−12.2%` (`−2.35 s`)** | `132.76 s` | **`121.12 s`** | **`−8.8%`** |
| **`squid-lang` `-O2` 16u** | `16.05 s` | **`14.72 s`** | **`−8.3%` (`−1.33 s`)** | `218.36 s` | **`195.96 s`** | **`−10.3%`** |
| **`blot2-head` `-O2` 8u** | `13.94 s` | **`12.35 s`** | **`−11.4%` (`−1.59 s`)** | `100.33 s` | **`86.29 s`** | **`−14.0%`** |
| **`selfhost` `-O2` 8u** | `9.27 s` | **`9.06 s`** | **`−2.2%`** | `56.11 s` | `60.66 s` | `+8.1%` |

- **Runtime parity (`examples/sorting.goose` `-O2`, CPU 7, 5 alternating rounds):** `34.64 → 34.56 ms` (`−0.2%`, bit-exact output).
- **`goosew` C emit (`--jobs 8`, `taskset -c 0-7`, 5 alternating rounds):** `squid-O0` `212.6 → 218.3 ms` (`81.72 → 80.94 MB`), `squid-O2` `197.7 → 199.4 ms` (`102.35 → 101.58 MB`), `blot2-O2` `134.5 → 134.0 ms` (`69.94 → 69.40 MB`), `selfhost-O2` `74.4 → 78.5 ms` (`44.16 → 43.92 MB`).

## Preserved Rejected Experiments

1. **Relaxing `GS_INLINE` to `inline` at `-O2`:** Cut `squid-lang` `u6`/`u12`/`u15` Clang `-O2` compile time by `−10.5%` (`23.50 → 21.03 s`), but regressed `examples/sorting.goose` `-O2` runtime by **`+34.4%`** (`35.1 → 47.1 ms`) because Clang declined to inline hot array helpers. Strictly gated `GS_INLINE → inline` on `!defined(__OPTIMIZE__)`.
2. **PreCompiled Header (`.pch`) for the shared preamble:** Pure parse time of the `3.78 MB` `squid-lang` preamble measured only `239.6 ms` (`-O0`) / `238.1 ms` (`-O2`) (`<2%` of unit compile time), so PCH build complexity was rejected.
3. **Uncapped quadratic unit weighting (`sz + sz²/262144`):** Over-weighted `1+ MB` functions on `selfhost` and `blot2` (shrinking `selfhost` `u3` to `3.23 s` while pushing `u0` to `8.54 s` and `blot2` `u0` to `12.38 s`). Replaced with capped `sz + 512 + sz * min(sz, 262144) / 524288`.

## Qualification (`scripts/qualify.py --since v2026.5-1 --jobs 8`, `636.0 s`)

- `bootstrap --verify`: exit `0`, `fixed_point: true`, `profile_used: false`
- `conformance`: `11,489 / 11,491` (`0` unexpected, `526.1 s` vs `1,301.5 s` before Batch 5)
- `conformance-native-units-3`: **`6,712 / 6,712`** (`0` unexpected, **`442.4 s`** vs `1,898.4 s` before Batch 5 — **`4.29×` faster** cold GCC split-unit qualification!)
- `conformance-memory64`: `4,773 / 4,779` (`0` unexpected)
- `native-checks`: `54 steps ok` (ASan/UBSan clean)
- `equivalence` vs `v2026.5-1`: **`0` non-native diffs** (`1,421` `native0` + `1,421` `native2` expected)
- `unit-tests`: **`222 / 222` ok** (`skipped=2`, `119.8 s`, including `test_const_scalar_arrays_and_chunked_init`)
