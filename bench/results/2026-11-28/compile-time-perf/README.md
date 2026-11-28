# Compile-Time Performance: Cache Identity, Parallel `.life` Hit & Frontend Typechecking

Date: **2026-11-28**

Paired alternating evaluation of the three-part compile-time performance batch landed after `v2026.4-8` (`ccd8e0c`):

1. **Fast `--cache-dir` identity & manifest digests (`selfhost/cache.goose`):** Register-hoisted `CacheSponge256` ARX sponge (`cache_sponge_hex`) replaces scalar SHA-256 for compiler-binary identity (`cache_compiler_identity`) and manifest `F` file/probe verification (`GOOSEW_CACHE_KEY_V2`, `GOOSEW_CACHE_V2`), while keeping `b_<sha256>.bin` artifact blobs standard SHA-256 and adding zero OS imports.
2. **Parallel `.life` hit preparation & fingerprinting (`selfhost/checker_lifetimes.goose`):** Deferred `life_canon_types`, `life_prepare_scope_ranges`, holder/closure tables, and 20 MiB `node_roots`/`function_frames`/`node_body` allocations until after `.life` hit check (`life_prepare_bodies`); O(V+E) generation-stamped `life_size_class_fast` and `life_relative_storage_fast`; packed `fn_meta` byte array; leaf-filtered `i32` BFS work queues (`life_queue_place`, `life_queue_hold`); parallel `gp_life_range` `mode == 3` (`rest_fns` analysis) and `mode == 4` (`life_fp_par_chunk` per-function fingerprinting with struct-first `life_fp_prehash_type` structural digests, `GOOSEW_LIFE_FP_V4`).
3. **Frontend typechecker & metadata speedups (`selfhost/{checker,model,parser,driver,sources}.goose`):** O(1) `node_extra_direct` array indexing for `id >= 0` (bulk zero-append growth); O(1) hash-indexed specialization lookup (`spec_hash_table` with layout-invariant `check_type_hash`); canonical interned `token_ident_key` fast path skipping `same_name`; `CheckScope.{has_fn_or_type, has_namespace}` scope-skip bits; O(1) persistent `check_copy_roots` sharing; short-list (`count <= 16`) `check_note_effect` deduplication with O(1) `F_CHECKED` eviction in `check_effect_rehash`; zero-shift lazy on-demand body re-parsing into a scratch `reparse_nodes` pool (`parse_reparse_function_body`); memoized `check_type_property_scan` and `TY_FN` fast path; precomputed `check_validate_parallel` & `check_validate_types` enabled for `--jobs 1` as well as multi-core.

## Pinned environment, sources & qualification

- **Host:** `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (`clang version 23.1.5`, AMD Ryzen 7 7800X3D). Concurrent host background load during this paired run was `loadavg 9.02–10.17`; baseline and candidate alternated back-to-back with reversed odd rounds so all relative deltas are apples-to-apples (quiet-host absolute timings from `v2026.4-7` remain recorded separately in [`../blot2-subsecond-and-wtime-aot/README.md`](../blot2-subsecond-and-wtime-aot/README.md)).
- **Pinned matched single-unit unprofiled Clang 23 `-O2` compilers (no PGO in either):**
  - **Baseline (`v2026.4-8` / `ccd8e0c`, unprofiled):** `sha256: 2f45ad7bc9e733e1…`
  - **Candidate (this batch, unprofiled, fixed-point verified):** `sha256: 009861ac56ef1e79…`
- **Qualification (`scripts/qualify.py` against pinned `v2026.4-7`/`v2026.4-8` baseline):**
  - Self-host fixed-point (`--verify`): **passed** (`34963c3480b8a68d…`)
  - Upstream conformance: **`10,790 / 10,801`** (`11` documented known gaps, **`0` unexpected failures**)
  - Memory64 conformance: **`4,771 / 4,779`** (`8` documented known gaps, **`0` unexpected failures**)
  - Output equivalence: **`10,061 / 10,061`**, **`0` differing** (100% bit-exact C, Wasm, and diagnostics)
  - Native runtime checks: **`54 / 54` ok**
  - Unit tests: **`176 / 176` ok** + **`11 / 11` `test_incremental_cache.py` ok**
  - Multi-core bit-identity (`BASE == CAND --jobs 1 == CAND --jobs 8`): verified bit-exact on Blot2 `-O0` (`e9f51ffca0faf6fb`, `8,473,856 B`), Blot2 `-O2` (`ec542b4490d45374`, `13,058,227 B`), `selfhost` `-O0` (`4591b0c3aaa07759`, `4,138,701 B`), and `selfhost` `-O2` (`078faca47f613d64`, `6,749,101 B`).

---

## Suite 1 — Blot2 (`79.0k LOC`, `172` files, `7,961` fns, `84` imports)

![Blot2 frontend and .life hit compile-time speedup](blot2_compile_perf.svg)

![Blot2 end-to-end edit to O2 native x64 run](blot2_e2e_turnaround.svg)

Every edited round mutates a live function body (`compileWithStaged` in `compile.goose` or `checkedAstList` in the 932 KB `check/check.goose`) with a unique round constant. All outputs are bit-exact (`fibonacci.blot` `e60d8276e536de01…`, `matrix_multiply.blot` `1c9da72962f91159…`).

| Blot2 scenario (matched unprofiled Clang 23 `-O2`, median of 5 alt. rounds) | `v2026.4-8` Baseline | **New Candidate** | Δ Total | Pure Typecheck | `.life` Phase |
|---|---:|---:|---:|---:|---:|
| Cold `-O0` Wasm64 (`--jobs 8`) | `2,076.1 ms` | **`1,974.8 ms`** | **`-4.9%`** (`-101 ms`) | `376.2 → 312.8 ms` (`-16.9%`) | `1,571.0 → 1,508.1 ms` |
| Edit `compile.goose` → `-O0` Wasm64 (`--jobs 8`) | `729.6 ms` | **`571.6 ms`** | **`-21.7%`** (`-158 ms`) | `409.0 → 329.7 ms` (`-19.4%`) | `131.3 → 95.0 ms` (`-27.6%`) |
| Edit `compile.goose` → `--check` (`--jobs 8`) | `609.1 ms` | **`508.5 ms`** | **`-16.5%`** (`-101 ms`) | `386.2 → 337.0 ms` (`-12.7%`) | `130.7 → 94.5 ms` (`-27.7%`) |
| Edit `compile.goose` → `--check` (`--jobs 1`, CPU 7) | `610.9 ms` | **`552.0 ms`** | **`-9.6%`** (`-59 ms`) | `364.8 → 332.3 ms` (`-8.9%`) | `136.5 → 133.0 ms` (`-2.6%`) |
| Edit `check/check.goose` (932 KB) → `-O0` Wasm64 (`--jobs 8`) | `678.9 ms` | **`583.4 ms`** | **`-14.1%`** (`-96 ms`) | `374.5 → 328.9 ms` (`-12.2%`) | `131.2 → 95.9 ms` (`-26.9%`) |
| Edit `check/check.goose` → `--check` (`--jobs 8`) | `600.9 ms` | **`496.7 ms`** | **`-17.3%`** (`-104 ms`) | `382.0 → 321.9 ms` (`-15.7%`) | `125.0 → 93.3 ms` (`-25.4%`) |
| Edit `check/check.goose` → `--check` (`--jobs 1`, CPU 7) | `600.3 ms` | **`541.9 ms`** | **`-9.7%`** (`-58 ms`) | `366.8 → 316.2 ms` (`-13.8%`) | `132.8 → 133.1 ms` (`+0.2%`) |
| End-to-end edit `compile.goose` → `goose-wtime-aot --inc-cache` (`fibonacci.blot`) | `0.983 s` | **`0.825 s`** | **`-16.1%`** (`-158 ms`) | `572 + 253 ms` | `.life` + per-fn O2 x64 |
| End-to-end edit `check/check.goose` → `goose-wtime-aot --inc-cache` (`fibonacci.blot`) | `0.933 s` | **`0.837 s`** | **`-10.3%`** (`-96 ms`) | `583 + 254 ms` | `.life` + per-fn O2 x64 |

---

## Suite 2 — `selfhost/` (`57.5k LOC`, `39` files, 5 alternating rounds)

![selfhost cache identity, .life hit, and cold compilation](selfhost_and_cache_perf.svg)

| `selfhost/` scenario (matched unprofiled Clang 23 `-O2`) | `v2026.4-8` Baseline | **New Candidate** | Δ Wall | Pure Typecheck | `.life` Phase |
|---|---:|---:|---:|---:|---:|
| **Warm `--cache-dir` whole-build hit (`--jobs 8`)** | `53.4 ms` | **`23.7 ms`** | **`-55.6%`** (`2.25×`) | — | cache hit |
| **Warm `--cache-dir` whole-build hit (`--jobs 1`, CPU 7)** | `53.2 ms` | **`24.5 ms`** | **`-53.9%`** (`2.17×`) | — | cache hit |
| **Edited `driver.goose` → `--check` (`.life` hit, `--jobs 8`)** | `262.0 ms` | **`200.6 ms`** | **`-23.4%`** (`-61 ms`) | `133.9 → 119.6 ms` | `47.5 → 31.2 ms` (`-34.5%`) |
| **Edited `driver.goose` → `-O0` Wasm64 (`.life` hit, `--jobs 8`)** | `322.5 ms` | **`252.1 ms`** | **`-21.8%`** (`-70 ms`) | `141.5 → 120.9 ms` | `50.1 → 30.3 ms` (`-39.5%`) |
| Cold `-O0` Wasm64 (`--jobs 8`) | `537.1 ms` | **`534.1 ms`** | `-0.6%` | `140.7 → 123.9 ms` (`-12.0%`) | `320.4 → 332.0 ms` |
| Cold `-O2` Wasm64 (`--jobs 8`) | `634.6 ms` | **`614.8 ms`** | **`-3.1%`** | `136.0 → 125.3 ms` (`-7.9%`) | `319.3 → 328.3 ms` |
| Cold `-O0` Wasm64 (`--jobs 1`, CPU 7) | `614.3 ms` | **`604.6 ms`** | `-1.6%` | `130.6 → 126.3 ms` | `326.6 → 330.2 ms` |

---

## Suite 3 — Everyday Examples (`examples/`, CPU 7, 5 alternating rounds)

All 8 runnable examples produce bit-exact `-O2` Direct Wasm with zero single-core regression (median across the 8 programs: `5.09 → 5.06 ms`):

| Example (`-O2` Direct Wasm, CPU 7) | `v2026.4-8` Baseline | **New Candidate** | Δ |
|---|---:|---:|---:|
| `squares` | `3.19 ms` | **`3.18 ms`** | `-0.3%` |
| `sorting` | `10.36 ms` | **`9.53 ms`** | **`-8.0%`** |
| `life` | `4.94 ms` | `5.04 ms` | `+2.2%` |
| `sudoku` | `4.97 ms` | **`4.54 ms`** | **`-8.6%`** |
| `sieve` | `5.21 ms` | `5.49 ms` | `+5.3%` |
| `maze` | `5.97 ms` | **`5.69 ms`** | **`-4.7%`** |
| `tour` | `4.91 ms` | `5.08 ms` | `+3.4%` |
| `vm` | `5.39 ms` | `5.56 ms` | `+3.2%` |

---

## Preserved Rejected / Corrected Experiments

1. **Per-function `ty_map` clearing in `life_fp_par_chunk` (rejected):** Initial parallel fingerprinting cleared each worker's type map after every function, forcing all 7,903 Blot2 functions to re-walk the entire `State` struct graph (`126` CPU samples in `life_fpw_hash_type`). Replaced with single-pass struct-first `life_fp_prehash_type` 128-bit structural digests.
2. **Hashing mutable `Type.length_storage` on `TY_ENUM` in `check_type_hash` (fixed):** `check_layout_nominal` updates `length_storage` from `-1` to `1`/`2` bytes after an enum is first referenced in a generic argument (`Option<TypeApplication>`), causing duplicate nominal instantiations on Blot2. Fixed by hashing `length_storage` only on `TY_ARRAY`/`TY_REF`/`TY_SLICE`.
3. **Re-parsing lazy function bodies directly into `p.nodes` and on `stdlib` `T_LAZY_BODY` functions (fixed):** Appending re-parsed AST nodes into `p.nodes` shifted subsequent C function IDs (`g_fn<id>`) on 11 equivalence rows, and `T_LAZY_BODY` stdlib bodies lex into the tail of `p.tokens` rather than `open + 1`. Fixed by parsing into a dedicated scratch `Checker.reparse_nodes` pool and excluding `library_node` functions, restoring **`0 / 10,061` differing** across full output equivalence.
4. **Inlining 15-line `life_queue_place` / `life_queue_hold` across 47 call sites (reverted):** Inlining the kind-filter helper into `life_prepare_nodes` inflated code size and slightly regressed 1-core `life_prepare_nodes` samples (`35.5 → 38.5`); keeping both functions non-`inline` preserved the `i32` leaf-filtered queue savings without code bloat.

## Reproduce

```sh
python3 bench/results/2026-11-28/compile-time-perf/measure.py < /dev/null
python3 bench/results/2026-11-28/compile-time-perf/plot.py < /dev/null
```

Raw data: [`results.json`](results.json). Charts: [`blot2_compile_perf.svg`](blot2_compile_perf.svg), [`selfhost_and_cache_perf.svg`](selfhost_and_cache_perf.svg), [`blot2_e2e_turnaround.svg`](blot2_e2e_turnaround.svg).
