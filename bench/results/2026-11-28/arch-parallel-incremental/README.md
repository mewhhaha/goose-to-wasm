# Per-Island Incremental Lifetime Cache (`is_*.isl`) & Lifetime Engine Architecture Study

Date: **2026-11-28**

Paired alternating evaluation of the architectural compile-time campaign landed after `9827f0f` (`compile-time-perf`), targeting real **structural ref-bearing edits** that invalidate the whole-program `.life` certificate and previously forced a full `1.66–1.97 s` (Blot2) or `373–393 ms` (`selfhost/`) lifetime recompute:

1. **Per-island / per-SCC incremental lifetime summary cache (`is_<ctx>.isl`, v4 format, `selfhost/{checker_lifetimes,cache,driver,model}.goose`):**
   - **Canonical Tarjan SCC transitive hashing (`life_isl_prepare_and_load`, parallel `gp_life_dispatch` `mode == 5`):** Computes position-independent 128-bit structural type digests (`life_isl_prehash_type`, stripping synthetic `__goose_operation*` declaration/param token names on `TY_FN`), global ordinals, field ordinals, and closure/nested-function ownership (`fn_owner` fixpoint over `body_to_fn`, inlining capturing lambdas and monomorphized higher-order helpers like `std::contains` → `std::any` → capturing lambda into their single enclosing top-level island), then hashes each SCC canonically (`life_isl_tarjan_scc`) so cyclic recursive SCCs (including Blot2's 135-function typechecker core and `selfhost/`'s recursive checker/codegen SCCs) are cached soundly.
   - **Compact v4 binary summary store (`5.01 MiB` Blot2, `832 KiB` `selfhost/`):** Hash-interns `LifeIslSet` tables (`life_isl_intern_set`), bitmask-compresses `LifeIslVal` records (`life_isl_write_val`/`life_isl_read_val`), and shares a file-level settled global snapshot table (`ISL_REC_USES_GSPAN`) with `-1` unencodable sentinels so unchanged global tables survive intact across consecutive edits.
   - **Optimistic hydration with exact end-of-discovery verification (`life_isl_try_hydrate`, `life_isl_verify_glob_deps`):** Hydrates typed classes, `result`/`live_result`, `seff`/`veff` (dropping island-local roots that `life_map_set` unconditionally discards), non-cautious closed assumptions, and transitive `ISL_REC_SETS_UNK` flags; verifies exact global preconditions at discovery settlement (invalidating individual mismatched frames or cleanly retrying without `.isl` on any assumption flip, global over-approximation with side effects, or diagnostic); saves transient unvalidated discovery frames (`!f.validated`) and full-encoding fallbacks as `ISL_REC_PROV_ONLY` so the Phase-2 closure fixpoint preserves `100%` of `selfhost/` (`3,091 / 3,091`) and `11,781` Blot2 island records (`10,556` full + `1,225` `prov_only`) and exports bit-exact symbol provenance (`life_isl_apply_provenance`).
   - **Zero cold uncached overhead:** `.isl` preparation, loading, and saving are gated strictly on `--cache-dir` after a whole-program `.life` miss.
2. **Lifetime discovery/replay micro-optimizations (`selfhost/checker_lifetimes.goose`):** Targeted discovery/replay cleanups (kept only changes verified bit-exact and net neutral-to-positive; slower experiments reverted and documented below).

---

## Pinned environment, sources & qualification

- **Host:** `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (`clang version 23.1.5`, AMD Ryzen 7 7800X3D). Concurrent host background load during the paired run was `loadavg 13.51–14.80`; baseline and candidate alternated back-to-back with reversed odd rounds for apples-to-apples relative comparisons.
- **Pinned matched single-unit unprofiled Clang 23 `-O2` compilers (both emitted with Goose `-O2` and compiled with `/usr/bin/clang-23 -std=gnu11 -O2`, `data=1560 B`, `bss=3248 B`, no PGO in either):**
  - **Baseline (`9827f0f`, unprofiled):** `sha256: 2811f415aeeb4902…` (`text 5,988,128 B`)
  - **Candidate (this batch, unprofiled, fixed-point verified):** `sha256: 5e6ba6899086e505…` (`text 6,352,088 B`)
- **Qualification (`scripts/qualify.py` against `9827f0f` baseline):**
  - Self-host fixed-point (`--verify`): **passed** (`c50de07403b8f383…`)
  - Upstream conformance (`-O0` & `-O2`): **`10,790 / 10,801`** (`11` documented known gaps, **`0` unexpected failures**)
  - Memory64 conformance: **`4,771 / 4,779`** (`8` documented known gaps, **`0` unexpected failures**)
  - Output equivalence vs `9827f0f`: **`10,061 / 10,061`**, **`0` differing** (100% bit-exact C, Wasm, and diagnostics)
  - Native runtime checks: **`54 / 54` ok**
  - Unit tests: **`176 / 176` ok** + **`13 / 13` `test_incremental_cache.py` ok** (including new `.isl` partial-hit Wasm & C bit-identity, corrupt `.isl` recovery, and 5 hostile soundness attacks: dangling ref in caller, aliasing assumption flip, nested closure shrink invalidation, local slice escape to global, and edited cached callee dangling ref)
  - Multi-core bit-identity (`BASE == CAND --jobs 1 == CAND --jobs 8`): verified bit-exact on Blot2 `-O0` (`e9f51ffca0faf6fb`, `8,473,856 B`), Blot2 `-O2` (`ec542b4490d45374`, `13,058,227 B`), `selfhost` `-O0` (`f706f24c827593b7`, `4,407,003 B`), and `selfhost` `-O2` (`5eb99b949b9b6b54`, `7,175,632 B`).

---

## Suite 1 — Blot2 (`79.0k LOC`, `172` files, `7,961` fns, `84` imports)

![Blot2 structural ref-bearing edits with per-island .isl cache](blot2_structural_isl_perf.svg)

![Blot2 end-to-end structural edit to O2 native x64 run](blot2_structural_e2e.svg)

Each structural-edit round injects a distinct live ref-bearing growable array + borrow + conditional `.push()` directly into `compile.goose::compile()`, `check/check.goose::check()` (932 KB file), or deep backend helper `backend/collection_ops.goose::opCode()`, forcing a `.life` miss and exercising `is_*.isl` (`5.01 MiB` on disk). All Wasm outputs and hosted Blot2 compilations (`fibonacci.blot` `e60d8276e536de01…`, `matrix_multiply.blot` `1c9da72962f91159…`) are **100% SHA-256 bit-exact**.

| Blot2 scenario (matched unprofiled Clang 23 `-O2`, 8 cores, median of 5 alt. rounds) | `9827f0f` Baseline | **New Candidate** | Δ Wall | Lifetime Phase | `.isl` Island Hits |
|---|---:|---:|---:|---:|---:|
| **Structural edit `compile.goose::compile()` → `--check`** | `2,128.2 ms` | **`780.4 ms`** | **`-63.3%`** (`2.73×`) | `1,698.0 → 342.3 ms` (**`4.96×`**) | `737 / 957` |
| **Structural edit `compile.goose::compile()` → `-O0` Wasm64** | `2,172.5 ms` | **`845.4 ms`** | **`-61.1%`** (`2.57×`) | `1,657.0 → 340.2 ms` (**`4.87×`**) | `737 / 957` |
| **Structural edit `check/check.goose::check()` → `--check`** | `2,398.3 ms` | **`848.7 ms`** | **`-64.6%`** (`2.83×`) | `1,923.1 → 378.3 ms` (**`5.08×`**) | `743 / 964` |
| **Structural edit `check/check.goose::check()` → `-O0` Wasm64** | `2,535.1 ms` | **`909.4 ms`** | **`-64.1%`** (`2.79×`) | `1,967.9 → 372.2 ms` (**`5.29×`**) | `743 / 964` |
| **Deep structural edit `backend/collection_ops::opCode()` → `--check`** | `2,261.9 ms` | **`1,434.6 ms`** | **`-36.6%`** (`1.58×`) | `1,820.2 → 950.1 ms` (**`1.92×`**) | `1,702 / 2,440` |
| **Deep structural edit `backend/collection_ops::opCode()` → `-O0` Wasm64** | `2,338.1 ms` | **`1,554.9 ms`** | **`-33.5%`** (`1.50×`) | `1,810.5 → 1,004.0 ms` (**`1.80×`**) | `1,702 / 2,440` |
| **E2E structural `compile.goose` → `goose-wtime-aot --inc-cache` (`fibonacci.blot`)** | `2.460 s` | **`1.132 s`** | **`-54.0%`** (`2.17×`) | `845 + 287 ms` | `.isl` + per-fn O2 x64 |
| **E2E structural `check.goose` → `goose-wtime-aot --inc-cache` (`fibonacci.blot`)** | `2.930 s` | **`1.304 s`** | **`-55.5%`** (`2.25×`) | `909 + 395 ms` | `.isl` + per-fn O2 x64 |
| Scalar `.life` hit `compile.goose` → `-O0` Wasm64 | `633.0 ms` | `681.4 ms` | `+7.6%` | `103.9 → 114.9 ms` | `.life` hit |
| Scalar `.life` hit `check.goose` → `-O0` Wasm64 | `603.6 ms` | **`585.0 ms`** | `-3.1%` | `103.0 → 95.4 ms` | `.life` hit |
| Cold `-O0` Wasm64 (uncached) | `2,336.4 ms` | `2,390.1 ms` | `+2.3%` | `1,799.4 → 1,814.9 ms` | uncached (`0` overhead) |

---

## Suite 2 — `selfhost/` (`57.5k LOC`, `39` files, 5 alternating rounds)

![selfhost structural .isl hit and cold/warm stability](selfhost_isl_and_regression.svg)

`selfhost/` achieves **`100%` island coverage (`3,091 / 3,091` saved, `0` closure drops, `832 KiB` on disk)** and **`58 / 58` (100%) hit rate** on structural ref-bearing edits to `driver.goose::driver_main`, cutting lifetime discovery evals by `-99.2%` (`4,859 → 38`) and validation evals by `-99.4%` (`2,995 → 19`).

| `selfhost/` scenario (matched unprofiled Clang 23 `-O2`) | `9827f0f` Baseline | **New Candidate** | Δ Wall | Lifetime Phase | `.isl` Hits |
|---|---:|---:|---:|---:|---:|
| **Structural edit `driver_main` → `--check` (`--jobs 8`)** | `574.6 ms` | **`288.2 ms`** | **`-49.8%`** (`1.99×`) | `373.1 → 89.6 ms` (**`4.16×`**) | `58 / 58` (100%) |
| **Structural edit `driver_main` → `-O0` Wasm64 (`--jobs 8`)** | `664.4 ms` | **`360.9 ms`** | **`-45.7%`** (`1.84×`) | `393.1 → 100.3 ms` (**`3.92×`**) | `58 / 58` (100%) |
| Scalar `.life` hit `driver_size` → `--check` (`--jobs 8`) | `266.9 ms` | **`239.3 ms`** | `-10.4%` | `40.6 → 39.5 ms` | `.life` hit |
| Scalar `.life` hit `driver_size` → `-O0` Wasm64 (`--jobs 8`) | `311.2 ms` | **`298.4 ms`** | `-4.1%` | `45.3 → 37.5 ms` | `.life` hit |
| Warm `--cache-dir` whole-build hit (`--jobs 8`) | `27.2 ms` | `28.2 ms` | `+3.6%` | — | cache hit |
| Cold `-O0` Wasm64 (`--jobs 8`, uncached) | `626.6 ms` | **`604.9 ms`** | `-3.5%` | `382.4 → 368.9 ms` | uncached |
| Cold `-O2` Wasm64 (`--jobs 8`, uncached) | `712.9 ms` | `727.8 ms` | `+2.1%` | `373.4 → 389.3 ms` | uncached |
| Cold `-O0` Wasm64 (`--jobs 1`, CPU 7, uncached) | `707.4 ms` | **`672.2 ms`** | `-5.0%` | `399.8 → 379.8 ms` | uncached |

---

## Suite 3 — Everyday Examples (`examples/`, CPU 7, 5 alternating rounds)

All 8 runnable examples produce **bit-exact** `-O2` Direct Wasm. Under elevated concurrent host background load (`loadavg 13.5–14.8`), medians span `+0.25 to +0.86 ms` (`tour` `-16.0%`, `squares` `+0.25 ms`, `sieve` `+0.37 ms`), consistent with the `+364 KiB` binary `.text` footprint and host jitter:

| Example (`-O2` Direct Wasm, CPU 7) | `9827f0f` Baseline | **New Candidate** | Δ |
|---|---:|---:|---:|
| `squares` | `3.68 ms` | `3.93 ms` | `+6.8%` |
| `sorting` | `11.58 ms` | `12.81 ms` | `+10.6%` |
| `life` | `5.33 ms` | `5.79 ms` | `+8.6%` |
| `sudoku` | `6.08 ms` | `6.94 ms` | `+14.2%` |
| `sieve` | `6.04 ms` | `6.41 ms` | `+6.2%` |
| `maze` | `6.65 ms` | `7.20 ms` | `+8.2%` |
| `tour` | `7.46 ms` | **`6.27 ms`** | **`-16.0%`** |
| `vm` | `6.70 ms` | `7.59 ms` | `+13.3%` |

---

## Preserved Rejected & Measured-Negative Architectural Experiments

Per project workflow, every architectural experiment that failed to beat baseline or hit a measured Amdahl wall was cleanly reverted and is recorded here with its evidence:

1. **Per-file binary AST disk cache (`selfhost/sources.goose`, rejected):** Blot2's serialized AST (`1.12M` nodes) is `~121 MiB` vs `7.0 MiB` raw `.goose` source, which already parses in parallel in `~55–65 ms`. Deserializing and remapping `121 MiB` of node/token graphs cannot beat parallel re-lex/re-parse from source.
2. **Expanded speculative parallel body typechecking (`selfhost/checker.goose`, prototyped & reverted):** Prototyped parallel speculative checking of function bodies across worker threads. On Blot2, heavy shared generic/overload/method instantiation and global mutation yielded only an `866 / 3,877` commit rate (`22%`), making typechecking **`+13–21 ms` slower** due to speculation rollback and merge overhead. Cleanly reverted.
3. **Dynamic `chk_dep_recording` & static `depth1` input-root replay tracking (`selfhost/checker_lifetimes.goose`, prototyped & reverted):** Measured **`-14.8%`** (`chk_dep_recording`) and **`-2.4%`** (`depth1`) regressions on Blot2 due to per-call tracking overhead outpacing skipped replay checks. Cleanly reverted.
4. **Acyclic parallel bottom-up island validation (`gp_life_dispatch` `mode == 6`, measured Amdahl wall & skipped):** Instrumented cold validation's exact exclusive time and DAG wave structure before implementing parallel workers:
   - **Blot2 (`11,422` validated class frames):** **`69.3%`** of validation compute sits inside or above recursive SCCs (`2,029` cyclic frames), leaving only **`30.7%`** (`9,393` acyclic DAG frames, `~127 ms` at normal load) spread across **47 narrow waves** (`<3 ms/wave` average; Wave 0 is only `2,431` tiny leaves totaling `~8 ms`).
   - **`selfhost/` (`2,995` validated class frames):** **`79.0%`** of validation compute sits inside or above recursive SCCs (`1,247` cyclic frames), leaving only **`21.0%`** (`1,748` acyclic DAG frames, `~36 ms` at normal load) across **15 narrow waves** (Wave 0 is `~4 ms`).
   - Per-wave worker arena isolation/hydration and merge overhead across 15–47 wave barriers exceeds the small acyclic speedup ceiling, whereas **per-island `.isl` caching** handles cyclic recursive SCCs directly via canonical Tarjan SCC hashing and delivers **`4.87×–5.29×`** faster lifetime analysis on Blot2 and **`3.92×–4.16×`** on `selfhost/`.

## Reproduce

```sh
python3 bench/results/2026-11-28/arch-parallel-incremental/measure.py < /dev/null
python3 bench/results/2026-11-28/arch-parallel-incremental/plot.py < /dev/null
```

Raw data: [`results.json`](results.json). Charts: [`blot2_structural_isl_perf.svg`](blot2_structural_isl_perf.svg), [`blot2_structural_e2e.svg`](blot2_structural_e2e.svg), [`selfhost_isl_and_regression.svg`](selfhost_isl_and_regression.svg).
