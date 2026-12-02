# Compile-speed batches on `main` (2026-12-02)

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
