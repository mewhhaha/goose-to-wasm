# Snapshot 83 | v2026.4-14

Snapshot 83 freezes the verified fixed-point C seed and Clang 23 PGO profile for `v2026.4-14`.

## Highlights since `v2026.4-13` (Snapshot 82)

- **Watch checked-body replay expansion (`4fcd5aa`):** Tarjan SCC mutual-recursion replay (`watch_chk_scc_id`), global named-constant replay eligibility, replay-build admission (re-recording newly edited functions without full-session decay, lifting rotating-edit replays from `4,856 → 6,977`), and structural `TY_TUPLE` fingerprinting.
- **Zero-copy watch caches & per-function lifetime FP caching (`182deee`):** Zero-copy `watch_wasm` body cache with rotating-edit admission and compaction, zero-copy resident `.isl` island columns, and per-function watch lifetime FP caching.
- **Bounded long-session watch memory & direct-AOT cache reuse (`891f726`):** Per-path superseded-version watch compaction across all 10 `watch_chk_*` backing arenas (eliminating periodic full-cache wipes: `1 → 0` wipes across 25 edits to 932 KiB `check/check.goose`, `−39.9%` at edit 19), slot-independent stdlib hashing, and `--cache-dir` intermediate-Wasm reuse for direct `--target aot-x64` / `--target aot-aarch64` builds (`−48.1%` on `selfhost/`, `−35.7%` on `examples/sorting.goose`).
- **Paired benchmarks & preserved negative results (`276ac33`):** Matched unprofiled Clang-23 `-O2` paired runs cut frozen 79.0k-line `squid-lang` (formerly Blot2) `--watch` rebuilds to `224.7 ms` scalar (`−14.6%`), `289.4 ms` structural (`−14.4%`), `240.6 ms` on 235 KiB `core` (`−17.7%`), and `229.4 ms` on rotating edits (`−25.4%`), plus `105.1 ms` scalar (`−26.4%`) / `168.0 ms` structural (`−15.0%`) on `selfhost/`. Five cold lifetime solver prototypes were measured and preserved as rejected experiments rather than shipping regressions. [Roadmap batches report and rejected experiments](../../../../bench/results/2026-12-02/roadmap-batches/README.md)

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `b7db5c787792680f0f30c8f33bb74a2458b9275ba75e48fd6724c3319a2b3f57` (two successive generations from Snapshot 82 produced identical C; `fixed_point: true`, `seed_matches_sources: true`).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `8ecea9489e9ebf8721fdd3a6464cde15df0e5f867316bbf3d608c0bed75583b4`, trained on four self-compilation workloads and four contract fixtures (`scripts/train_bootstrap_profile.py`), reserving `squid-lang` (Blot2) for measurement. Verified default profiled bootstrap executable SHA-256: `1f7de02e549d3645f2b548cadc6024e816cb63e06401718a7705c2c0553ba52c` (`profile_used: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`96.8 s`):** Default conformance `10,790 / 10,801` (0 unexpected), memory64 conformance `4,771 / 4,779` (0 unexpected), `54` native checks ok, `214` unit tests ok (`31/31` incremental cache & `--watch` tests), and **`0 / 10,061` equivalence diffs** against `v2026.4-13`. [Qualification summary](qualification.json)
