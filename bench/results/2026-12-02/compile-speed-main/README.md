# Compile-speed batches on `main` (2026-12-02)

![Paired compile-speed results on frozen Blot2 comparing v2026.4-12 with 2026-12-02 (7416534)](compile-speed.svg)

Pinned frozen inputs:

- Frozen Blot2 tree (`build/blot2-head-probe`, §5.2 `finishReflection` patch): `f887cd5df6b7c1b7e66d2d8064b360bf58f6fc72a7b6f62429f40a6e1611cdc9`
- Frozen stdlib (`build/snapshot79/stdlib-190ba2e`): `0e55e384d1c0c5d016cef7ff388babfe51c5c2f769b13e6c6b0e815616b6c075`
- Reference baseline binary (`v2026.4-12`, unprofiled single-unit Clang 23.1.5 `-O2`): `build/baselines/v2026.4-12/goosew`

All paired measurements alternate execution order across 5 rounds after 1 warmup per binary, pinned with `taskset -c 0-7`, using matched unprofiled single-unit Clang 23 `-O2` binaries and verifying byte-identical outputs and stderr on every round.

## Batch 1: `-O2` optimizer prepass, inline cost cache & named-result memoization

Changes (`selfhost/optimizer.goose`, `selfhost/checker_lifetimes.goose`):

- Piggybacked call-graph, `ext_owner`, strict-dependency, unknown-callee, and self-loop flags onto parallel `opt_collect` / `opt_collect_parallel`, followed by an iterative Tarjan SCC pre-pass (`opt_precompute_inline_deps`) setting sound `OPT_DEP_KNOWN` / `OPT_SDEP_KNOWN` bits.
- Added a direct read-only tree scan (`opt_separate_tree_direct`) for the first 16 slow-path inline-separation queries (avoiding ~39 MB `watch_heads`/`slots` allocation when only a few queries miss the fast path) plus O(1) callee skipping when `OPT_SDEP_KNOWN && !OPT_SDEP_BAD`.
- Cached `opt_inline_cost` (`fn_inline_cost: i16[>..]`) for `OPT_DONE` callees, replaced unbounded inline remap array growth with non-shrinking cursor lengths (`maps_len`, `node_maps_len`, `proof_len`), and filtered `node_maps` to jump targets.
- Memoized `life_type_may_need_named_result_cached` and skipped AST leaves in `life_named_results_into` / `life_refresh_named_results_for`.

Qualification (`batch1-qualify.json`): `fixed_point: true`, conformance `10,790/10,801` (0 unexpected), memory64 `4,771/4,779` (0 unexpected), 54 native checks ok, all unit tests passed, and **`0 / 10,061` equivalence diffs** vs `v2026.4-12` (`68.40 s → 65.47 s`).

Paired 5-round results (`batch1-optimizer.json`, load `2.72 → 3.59`):

| Workload | Baseline wall | Candidate wall | Paired wall diff | Paired CPU diff | Optimizer phase | Paired opt diff |
|---|---:|---:|---:|---:|---:|---:|
| Blot2 `-O0`, 8 jobs | 1,542.8 ms | 1,548.8 ms | −25.4 ms | −21.1 ms | 12.2 → 11.4 ms | −1.0 ms (−8.5%) |
| Blot2 `-O2`, 8 jobs | 1,657.3 ms | 1,645.9 ms | −40.7 ms | −49.5 ms | 100.8 → 69.0 ms | −33.4 ms (−33.1%) |
| Blot2 `-O2`, 1 job | 1,961.5 ms | 1,889.9 ms | −50.0 ms | −48.2 ms | 120.4 → 93.7 ms | −29.0 ms (−24.1%) |
| Selfhost `-O2` Wasm64, 8 jobs | 482.5 ms | 462.1 ms | −22.5 ms | −13.4 ms | 56.5 → 42.5 ms | −17.6 ms (−31.2%) |
| Selfhost `-O2` C, 8 jobs | 538.2 ms | 506.3 ms | −33.5 ms | −34.2 ms | 55.8 → 41.9 ms | −15.3 ms (−27.4%) |

## Batch 2: Cold lifetime solver optimizations

Changes (`selfhost/checker_lifetimes.goose`):

- **Sound active-ancestor skip & `dep_groot_refs` preservation:** Snapshotted active recursive-ancestor observable state (`LifeActSnap`) on discovery entry so `life_class_frame_is_clean` treats unchanged active ancestors as clean without stamping `dep_clean_pass` or `checked_revision`; preserved live `dep_groot_refs` across `life_reclaim_alts`.
- **Root-stamped cross-pass discovery skipping (`life_class_call`):** Reused checker dependency recording with per-call `call_ks32` caching (`life_map_set`/`life_typed_set`) and pre-filled parent root tracking (`life_class_set`) to skip unchanged discovery calls across passes (`replayed_epoch == -3`), including sound recursive island callers validated against `replayed_rec == l.recursion_epoch`.
- **Hot solver memos (`life_class_any_make`, `life_class_answer_roots`, `life_overlay_folded`, `life_live_contents`):** Added 2-way 64K `any_make_memo` (76.4% hit rate on Blot2), 2-way 16K `alias_q4_memo` for `query == 4` (48.5% hit rate on Blot2) with non-class/non-param deep-loop skipping, 2-way 64K `overlay_memo` (83.6% Blot2 / 97.8% selfhost hit rate), 8K `live_contents_memo`, 4096-entry `held_own_memo`, and 128K `typed_held_memo`.
- **Validation `shrink_clean` & `val_shrinks_only` call skipping:** Added per-frame `local_grow_epoch` and `LifeFuture` block-suffix tracking (`seq_id`, `step`), checked `any_live_g == 0` before `life_mark_future_globals`, fixed `entry.all` under `skip_globals`, and enabled suffix-aware `skip_val` for `val_shrinks_only` callees.

Qualification & verification (`batch2-qualify.json`): `fixed_point: true`, conformance `10,790/10,801` (0 unexpected), memory64 `4,771/4,779` (0 unexpected), 54 native checks ok, all unit tests passed (including `tests.test_incremental_cache` 16/16), and **`0 / 10,061` equivalence diffs** vs Batch 1 (`67.65 s → 66.17 s`). Separately verified exact structural lifetime fingerprints (`fingerprint.inc`: exact match on selfhost `discovered`/`validated`/`proofs` and Blot2 `discovered` `root.contents`/`cells`/`effects`/`exits`, all `validated` tables, and `proofs`) and forced-class (`LIFE_CONCRETE_FRAMES = 4`) equivalence across 50/50 contract cases (0 diffs).

Paired 5-round results vs Batch 1 (`batch2-lifetimes.json`, load `5.79 → 4.32`, matched unprofiled Clang 23 `-O2`):

| Workload | Batch 1 wall | Batch 2 wall | Paired wall diff | Paired CPU diff | Lifetime phase | Paired lifetime diff |
|---|---:|---:|---:|---:|---:|---:|
| Blot2 `-O0`, 8 jobs | 1,762.9 ms | 1,721.9 ms | −43.9 ms | −41.2 ms | 1,343.8 → 1,237.3 ms | −74.4 ms (−5.5%) |
| Blot2 `-O0`, 1 job | 1,859.0 ms | 1,776.2 ms | −43.1 ms | −50.7 ms | 1,287.4 → 1,206.9 ms | −61.1 ms (−4.7%) |
| Blot2 `-O2`, 8 jobs | 1,866.7 ms | 1,761.0 ms | −105.6 ms | −110.3 ms | 1,353.8 → 1,274.0 ms | −101.9 ms (−7.5%) |
| Selfhost `-O0` Wasm64, 8 jobs | 444.7 ms | 438.1 ms | −6.0 ms | −7.0 ms | 266.7 → 257.5 ms | −6.5 ms (−2.4%) |
| Selfhost `-O2` C, 8 jobs | 567.7 ms | 546.0 ms | −24.6 ms | −17.3 ms | 272.2 → 245.6 ms | −17.4 ms (−6.4%) |
| Blot2 warm structural (`--cache-dir`), 8 jobs | 571.5 ms | 570.5 ms | +3.9 ms | −3.5 ms | 141.9 → 140.5 ms | −3.8 ms (−2.7%) |

### Preserved rejected experiment (Batch 2)

- **Prototype A (eager in-place `local_iter` retries inside `life_class_eval`):** Retrying `self_dirty` / `!sver_ok` frames immediately during Pass 1 re-evaluated 2,578 frames up front (`+55 ms`) while avoiding only 1,443 Pass-2 evaluations because callers of recursive/unsealed callees still re-ran in Pass 2 (net `-24 ms` on Blot2, `+3.9 ms` regression on selfhost). Rejected in favor of cross-pass root-stamped skipping and active-ancestor cleanliness.

## Batch 3: Generic `fn_has_nested` fix, resident `--watch` checked-body replay & O(1) Wasm body cache

Changes (`selfhost/checker_lifetimes.goose`, `selfhost/checker.goose`, `selfhost/parser.goose`, `selfhost/codegen.goose`, `selfhost/driver.goose`, `tests/test_incremental_cache.py`):

- **Layer 1 — Generic `fn_has_nested` & `TY_TUPLE` lifetime hashing (`selfhost/checker_lifetimes.goose`):** Fixed `fn_has_nested` false positive on generic specializations (`functions[ps] != id`) that had blocked lifetime-cache eligibility on 2,925 specializations, and fixed `life_fp_hash_type`, `life_fp_prehash_type`, and `life_isl_prehash_type` to hash `TY_TUPLE` by element types and count rather than syntax node tokens/flags.
- **Layer 3 — Resident `--watch` checked-body replay (`selfhost/checker.goose`, `selfhost/parser.goose`, `selfhost/driver.goose`):** Added whole-session checked-body replay across unchanged source files (`watch_source_modules[sid] == entry.mod_id`) covering top-level non-recursive and direct self-recursive source functions (`watch_chk_fns`), synthesized aggregate operation helpers (`c.operation_functions`), and pre-order generic specializations (`watch_chk_specs`). Skips `parse_deferred_body` on hits by materializing recorded dynamic tokens (`WatchChkDynTok` + `watch_chk_str_pool`), preserves pristine `T_LAZY_BODY` reparsing for `const T[:]` specializations, and validates every callee summary (`F_DIVERGES`, `F_RETURNS`, `F_CAPTURE`, `F_NONLOCAL`, `effects`, `return_roots`, return type), active recursion cycles, deferred generic bodies (`F_DEFERRED`), and prime-build diagnostics.
- **Layer 2-slim — O(1) parallel `--watch` Wasm body cache (`selfhost/codegen.goose`, `selfhost/checker.goose`, `selfhost/driver.goose`):** Added an O(1) pre-patch Wasm body cache inside `cg_emit_parallel` (`-O0` watch builds, `m.functions.len >= 64`) keyed on a module contract hash (`cg_watch_module_hash` covering helpers, imports, signatures, globals, and stable per-function contracts/identities) plus per-function `watch_fn_replay_key` and normalized provenance/binding hash (`cg_watch_fn_prov_hash`), copying pre-patch `WasmBatchOut` slices (rebasing `RegionCall.node`) across worker threads and sizing buckets from exact cached byte/request lengths.
- **Hostile `--watch` invalidation tests (`tests/test_incremental_cache.py`):** Added 3 multi-step `--watch` tests verifying byte-identical Wasm and stderr across callee divergence flips, `return_roots` flips, newly introduced mutual recursion cycles, struct/enum/const/deferred-generic edits, parallel Wasm cache data/global/specialization-swap invalidations, and prime-build error recovery with warnings.

Qualification (`batch3-qualify.json`): `fixed_point: true`, conformance `10,790/10,801` (0 unexpected), memory64 `4,771/4,779` (0 unexpected), 54 native checks ok, all unit tests passed (including `tests.test_incremental_cache` 19/19), and **`0 / 10,061` equivalence diffs** vs Batch 2 (`90.59 s → 86.02 s`, **−5.0%**).

### Paired 5-round `--watch` results on frozen Blot2 (`batch3-watch.json`)

Matched unprofiled Clang 23 `-O2` binaries (`v2026.4-12` vs Batch 2 vs Batch 3), pinned with `taskset -c 0-7`, host load `13.53 → 11.52`, 100% bit-exact Wasm and stderr across all 30 runs:

| Edit kind | `v2026.4-12` | Batch 2 | Batch 3 | Paired Batch 3 vs `v2026.4-12` | Paired Batch 3 vs Batch 2 | Breakdown (Batch 3) |
|---|---:|---:|---:|---:|---:|---|
| Blot2 `--watch` scalar (`-O0`, 8 jobs) | 407.8 ms | 428.1 ms | **327.4 ms** | **−103.1 ms (−25.3%)** · CPU −130 ms | **−123.8 ms (−28.9%)** · CPU −170 ms | `pchk` 253.0 → 177.8 ms · `life` 53.5 → 46.4 ms · `be` 47.2 → 38.2 ms · 5,905 bodies replayed · 5/5 `.life` hits |
| Blot2 `--watch` structural (`-O0`, 8 jobs) | 457.7 ms | 494.1 ms | **355.7 ms** | **−115.0 ms (−25.1%)** · CPU −150 ms | **−115.7 ms (−23.4%)** · CPU −170 ms | `pchk` 253.3 → 168.7 ms · `life` 115.0 → 100.6 ms · `be` 46.5 → 37.8 ms · 5,905 bodies replayed · 85/108 `.isl` hits |

### Paired 5-round cumulative one-shot results vs `v2026.4-12` (`batch3-cumulative.json`)

Matched unprofiled Clang 23 `-O2` binaries (`v2026.4-12` vs Batch 3 = Batches 1+2+3 cumulative), pinned with `taskset -c 0-7`, 100% bit-exact outputs and stderr on every round. Note: shared-host load rose sharply mid-run (`6.88 → 17.55`, heavy concurrent background builds), inflating variance on shorter and cached runs:

| Workload | `v2026.4-12` wall | Batch 3 wall | Paired wall diff | Paired CPU diff | Phase notes |
|---|---:|---:|---:|---:|---|
| Blot2 `-O0`, 8 jobs | 1,958.4 ms | **1,887.5 ms** | **−83.2 ms (−4.2%)** | −98.6 ms (−4.5%) | `life` 1,508.2 → 1,429.3 ms |
| Blot2 `-O0`, 1 job | 3,001.5 ms | **2,371.6 ms** | **−629.9 ms (−21.0%)** | −275.1 ms (−11.0%) | `life` 1,922.2 → 1,583.3 ms |
| Blot2 `-O2`, 8 jobs | 2,021.6 ms | **1,846.9 ms** | **−236.7 ms (−11.7%)** | −148.3 ms (−6.2%) | `life` 1,454.6 → 1,313.2 ms · `opt` 122.3 → 81.6 ms (−33.3%) |
| Selfhost `-O0` Wasm64, 8 jobs | 549.6 ms | 506.9 ms | +18.1 ms (+3.3%) | +25.4 ms (+3.5%) | noisy under load 14–17 (`life` 337.1 → 307.8 ms) |
| Selfhost `-O2` Wasm64, 8 jobs | 586.6 ms | 603.0 ms | −4.1 ms (−0.7%) | +2.3 ms (+0.3%) | `opt` 70.2 → 50.0 ms (−28.8%) |
| Selfhost `-O2` C, 8 jobs | 687.7 ms | 697.0 ms | −12.4 ms (−1.8%) | −19.8 ms (−2.2%) | `opt` 66.2 → 55.9 ms · `life` 326.6 → 313.7 ms |
| Blot2 unchanged `--cache-dir`, 8 jobs | 19.4 ms | 20.8 ms | +1.5 ms (+7.7%) | +1.1 ms (+5.6%) | whole-build cache hit preserved |
| Blot2 warm scalar `--cache-dir`, 8 jobs | 517.4 ms | 515.8 ms | −16.4 ms (−3.2%) | +4.6 ms (+0.6%) | `life` 72.0 → 59.8 ms |
| Blot2 warm structural `--cache-dir`, 8 jobs | 845.2 ms | 1,244.1 ms | +20.1 ms (+2.4%) | +22.2 ms (+1.9%) | heavy host spike on rounds 1–4 (`r0`: 759.0 → 671.1 ms; `isl` 82/104 → 85/108) |

### Preserved rejected experiment (Batch 3)

- **Layer 2 v1 (content-hashed `--watch` Wasm body cache):** Pre-hashing AST subtrees and types serially across all 7,876 functions cost `13.7 ms` on main against `~20 ms` of 8-thread parallel Wasm emission, resulting in a `+20 ms` net wall-time regression. Reverted and replaced by Layer 2-slim (`cg_watch_module_hash` + O(1) `watch_fn_replay_key` lookup), which cut backend wall time by `−8.4 ms` scalar / `−7.2 ms` structural with zero AST pre-hashing.

## Separate PGO reference run (`pgo-reference.json`)

Separate 5-round reference measurements on the locally installed Clang 23.1.5 PGO build of `7416534` (`sha256: f3d707cf086d127ad1eee96c457af4ea24592d340ec4a89cf7bda3ebcba2e02b`, trained on the standard `selfhost` + contract fixture suite, pinned with `taskset -c 0-7`, shared-host load `7.80–11.70`, outputs verified bit-exact against `v2026.4-12`):

| Workload (PGO `7416534`, 8 jobs) | Median wall | Breakdown / notes |
|---|---:|---|
| Blot2 cold `-O0` Wasm64 | **1,889.8 ms** (`1.89 s`) | `life` 1,418.6 ms · `opt` 17.5 ms · `be` 72.3 ms |
| Blot2 cold `-O2` Wasm64 | **1,852.5 ms** (`1.85 s`) | `life` 1,331.2 ms · `opt` 89.3 ms · `be` 81.9 ms |
| Blot2 unchanged `--cache-dir` | **22.5 ms** | whole-build cache hit |
| Blot2 `--watch` scalar (`-O0`) | **328.3 ms** | `pchk` 168.5 ms · `life` 56.2 ms · `be` 43.3 ms · 5,905 bodies replayed · 5/5 `.life` hits |
| Blot2 `--watch` structural (`-O0`) | **398.3 ms** | `pchk` 163.2 ms · `life` 117.2 ms · `be` 39.4 ms · 5,905 bodies replayed · 85/108 `.isl` hits |
| Selfhost `-O0` Wasm64 | **456.8 ms** | `life` 269.4 ms · `be` 27.7 ms |
| Selfhost `-O2` Wasm64 | **525.4 ms** | `life` 270.9 ms · `opt` 48.5 ms · `be` 51.0 ms |
