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
