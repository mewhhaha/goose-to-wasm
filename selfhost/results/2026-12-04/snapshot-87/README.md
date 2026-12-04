# Snapshot 87 | v2026.5-2

Snapshot 87 freezes the verified fixed-point C seed and Clang 23 PGO profile for `v2026.5-2`, bundling the two post-`v2026.5-1` compile-speed breakthroughs (Batch 5 downstream C compilation + Batch 6 `goosew` C backend & cold lifetime solver speedups) while preserving full upstream Goose `v2026.5` (`3fcfb2fd`) parity and `0` non-native equivalence diffs.

## Highlights since `v2026.5-1` (Snapshot 86)

- **Native C compile-time breakthrough (`f099476`, [report](../../../bench/results/2026-12-04/clang-compile-speed/README.md)):** Redefining `GS_INLINE → inline` only under `!defined(__OPTIMIZE__)` in `native/storage.h` (keeping verbatim upstream `native/runtime/runtime.h` untouched), zero-call `g_ref`/`g_ptr`/`g_owner` C macros, constant scalar array literals emitted as `static const` + `memcpy`, skipping redundant empty `[]` global initializers + chunking `g_initialize()` across `G_UNITS`, and capped compile-cost unit weighting cut downstream split `clang-23` `-O0` builds by **`−65.9%` to `−73.3%`** (**`2.94×–3.74×`**, `146.7k`-LOC `squid-lang` 16u `11.27 → 3.01 s`, `selfhost` 8u `5.56 → 1.53 s`), cut `-O2` builds by **`−8.3%` to `−12.2%`** (`squid-lang` 8u `19.25 → 16.90 s`, `blot2` 8u `13.94 → 12.35 s`), sped up cold GCC split-unit qualification by **`4.29×`** (`1,898 → 442 s`), and kept `0` `-O2` runtime regression (`examples/sorting.goose` `34.64 → 34.56 ms`).
- **`goosew` C backend & cold lifetime checking breakthrough (`caa263b`, [report](../../../bench/results/2026-12-04/goosew-compile-speed/README.md)):** Fused `cc_collect_captures`/`mark_located_functions`/`cc_compute_needs_env` into a single AST walk (`cc_analyze_tree` / `cc_analyze_functions`) with pre-sized `gp_grow_u8` C assembly, guarded lifetime post-scans (`life_check_defer_named_results`, `life_check_named_result_conversions`), zero-copy `const [>..]&` sharing of 8 frozen lifetime arrays across `life_par_val_worker` (eliminating dead `size_classes`/`relative_storage` copies and cutting `--jobs 8` peak RSS up to `−8.2%`), and bounded in-place local (`settle_iter < 2`) + closed-SCC (`child_min_back == my_chain`, `settle_iter < 4`) fixpoint settlement in `life_class_eval` (`5 → 4` discovery passes on `squid`/`blot2`, `4 → 3` on `selfhost`). In matched unprofiled Clang-23 `-O2` 5-round paired benchmarks, all 10 workloads improved (`−2.0%` to `−16.2%` wall / `−4.4%` to `−16.7%` CPU, `−13.5%` to `−45.0%` C backend, `0 / 10,526` equivalence diffs vs `f099476`).

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `e6d29dab02ca08475108c68889741f3398c78159e563edd774b3b34732ee9e28` (`40,812,212 B` C, `7,462,667 B` gzipped; stage 2 = stage 3 from Snapshot 86 seed `6f67e0f3…`; `fixed_point: true`, `seed_matches_sources: true`).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `6ac010ef4a9cf9191e57ce2316286eac30462f1ed056abd64d812308fb012d86`, trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `403c39e6a275aba2f3e3752df81bbd56a50e550fda3d880f21670a997ae2c4b9` (`profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`178.1 s`, `--since v2026.5-1 --jobs 8`):** Default conformance **`11,489 / 11,491`** (`0` unexpected; only 2 known wasm32 `5e21f78e5a` rows), 3-unit split-native conformance **`6,712 / 6,712`** (**100.00%**, `0` failures), memory64 conformance **`4,773 / 4,779`** (`0` unexpected; 6 known 32-bit capacity rows), **`54`** native checks ok, **`222`** unit tests ok (`skipped=2`), and `equivalence` vs `v2026.5-1` (`10,526` compared, `48.630 → 44.985 s`, `2,842` expected Batch 5 native C diffs: `1,421` `native0` + `1,421` `native2`, **`0` non-native diffs**). [Qualification summary](qualification.json)

## Labeled PGO release-to-release reference (`v2026.5-1` PGO vs `v2026.5-2` PGO)

3 alternating paired rounds on AMD Ryzen 7 7800X3D (8C/16T, `loadavg 6.27–7.49`), comparing frozen PGO release binaries `v2026.5-1` (`dcd37804ea80…`) vs `v2026.5-2` (`403c39e6a275…`), median ms:

| Workload (`--jobs 8`) | `v2026.5-1` wall | `v2026.5-2` wall | Wall Δ | `v2026.5-1` CPU | `v2026.5-2` CPU | CPU Δ | Life Δ | Backend Δ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`squid-c-O0-j8`** (`146.7k` LOC) | `2,347.4` | **`2,049.1`** | **`−12.7%`** | `3,748.2` | **`3,241.5`** | **`−13.5%`** | `−8.0%` | **`−46.0%`** (`223.9 → 121.0`) |
| **`squid-c-O2-j8`** (`146.7k` LOC) | `2,318.1` | **`2,148.2`** | **`−7.3%`** | `3,839.2` | **`3,439.0`** | **`−10.4%`** | `−8.4%` | **`−31.8%`** (`212.2 → 144.8`) |
| **`blot2-c-O0-j8`** (`79.0k` LOC) | `1,632.1` | **`1,498.8`** | **`−8.2%`** | `2,709.4` | **`2,483.1`** | **`−8.3%`** | `−5.3%` | **`−43.0%`** (`145.6 → 83.0`) |
| **`blot2-c-O2-j8`** (`79.0k` LOC) | `1,740.8` | **`1,543.9`** | **`−11.3%`** | `2,944.4` | **`2,537.3`** | **`−13.8%`** | **`−11.0%`** | **`−35.5%`** (`144.6 → 93.2`) |
| **`selfhost-c-O0-j8`** | `514.9` | **`491.8`** | **`−4.5%`** | `1,022.8` | **`966.6`** | **`−5.5%`** | `−6.9%` | `−13.0%` (`43.0 → 37.4`) |
| **`selfhost-wasm64-O0-j8`** | `502.0` | **`470.4`** | **`−6.3%`** | `1,023.4` | **`967.1`** | **`−5.5%`** | **`−12.6%`** | `+6.6%` (`24.2 → 25.8`) |
