# Snapshot 93 (`v2026.6-4`)

Release snapshot for `v2026.6-4` (on top of `v2026.6-3` / Snapshot 92), consolidating PR #20 (`perf/next-wave`) and PR #21 (`perf/higher-concurrency`): optimizer inline templates, frontend/validation/lifetime speedups, resident `-O2` `--watch`/`--daemon` sessions, dual independent native thread pools, 16-core `--jobs auto`, speculative overlap across `wasm-direct` / `--target c` / `aot-x64` / `aot-aarch64`, and multi-worker work-stealing portable Wasm64 streaming emission (`--slim`).

## Highlights since `v2026.6-3` (Snapshot 92)

- **Next-wave compiler speedups & resident `-O2` daemon (PR #20, `e6ace93`, [report](../../../bench/results/2026-12-14/next-wave/README.md)):**
  - Optimizer inline call templates, dead-branch/expression metadata skipping, and zero-shrink scratch reuse (`-26.9%` guest optimizer instructions).
  - Direct O(1) scope-0 `CheckGlobalSlot` lookup, monotonic `any_linear_type` / `any_coro_fn`, `u64` active-kind bitmask validation, cold-path outlining in `check_expression`, and DAG-safe `LifeStmtSym` sorted local-symbol indexing.
  - Native speculative lifetime-backend overlap (`gp_overlap_*` + in-process `wtime-aot` FFI) and resident `-O1`/`-O2` / `--check` `--watch`/`--daemon` sessions via cloned snapshot re-optimization (`94.2 ms` warm `-O2` body edit, `1.93 ms` unchanged repeat on `selfhost`, 100% SHA-256 bit-exact).
  - Portable Wasm64 `--slim` builds (`4.79 MB` with `--pipeline --outline --bundled-host --worker-arrays --slim`, `-20.7%` vs `v2026.6-3`), streaming worker emission, and deferred per-function bounds proving.
- **Higher-concurrency scaling (PR #21, `b64abd7`, [report](../../../bench/results/2026-12-14/higher-concurrency/README.md)):**
  - Dual independent native thread pools (`g_cpools[2]` routed by TLS `g_cpool_id` in `native/compiler_parallel.h`) eliminating frontend/overlap pool contention, and `g_cpool_default_jobs()` raised from `8` to `16` logical CPUs.
  - Expanded speculative native overlap to `--jobs >= 2`, `--target c` (`1.17×–1.24×` faster across `j = 2..16, auto`), and `--target aot-aarch64` (`goose_wtime_prepare_opt` in `host/wtime-aot-ffi/src/lib.rs`, `1.04×–1.06×`).
  - Deferred `check_validate_parallel` into `Pool 1` (preserving exact serial diagnostic order on fallback), zero-copy immutable `text`/`sources`/`tokens` borrowing, and 7 dropped buffer copies (**`-32 to -50 MiB` peak RSS** on `wasm-direct` at `j = 4..16, auto`), plus tuned dual-pool splitting and `p.jobs * 2` Wasm emission buckets.
  - Parallel `LifeBodyCol` lifetime prep fusion (`mode == 3`) and `wn >= 128` modular threshold.
  - Multi-worker work-stealing portable Wasm64 streaming emission (`K = min(cg_split_budget, 4)` `cg_cs_worker` threads + flat POD replay buffer): `1.161×` cached Wasmtime AOT `--jobs auto` (`679.2 → 584.8 ms`, `worker_join_ns` `102.4 → 12.5 ms`), `1.095×` standard, and `1.031×–1.057×` on Node V8 at explicit `j = 3..8` while keeping `--v8 --jobs auto` conservative on `Emit-0` (`1.003×`).
- **Fresh `v2026.6-4` self-build & 80-run reference benchmarks ([report](../../../bench/results/2026-12-14/v2026.6-4/README.md)):**
  - Profiled `v2026.6-4` on frozen `aeb051c` (quiet host, `0.0–0.5` background CPUs) vs separate pinned upstream Goose `v2026.6` + Clang (`260.51 s`, `1.8` background CPUs): **`0.269 s`** Direct Wasm64 (**`967×`**) and **`0.555 s`** native Linux x64 via in-process `wtime-aot` (**`470×`**), both rebuilding the exact `9,892,635 B` Wasm64 compiler byte for byte.
  - 80-build Wasm64 reference suite (`8` quiet runs × `10` modes, exact `9,810,934 B`): **`0.271 s`** native `--jobs auto` (`0.280 s` `j=8`, `0.437 s` `j=1`), **`0.493 s`** cold FastCompile `--jobs auto` (`worker_join_ns = 0.0 ms`, `238 ms` lifetime, `78 ms` translation, `9.6 ms` launch), **`0.532 s`** FastCompile `j=3`, **`0.626 s`** regular `wtime-aot` `j=3`, **`0.814 s`** V8 `j=3`, and **`0.421 s`** cached `wtime-aot` `--jobs auto`.

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `8a03e78e0f13a33ece48296d5ec0dc68e113867f4ede3fe1d2a2cf359ad411cb` (`46,301,089 B` C, `9,073,883 B` gzipped, `compressed_sha256` `fc2a904ef2364e0485c02cefd139dc9da2c36ce0fca18247e2cd24e8a98c7cb7`; stage 2 = stage 3 from Snapshot 92 `b4a3204a4501...`; `fixed_point: true`, `seed_matches_sources: true`). Source bundle `bootstrap/sources.tar.gz`: `384b2c5d3575cc9912446ccf3c9f91876fe719a0234c3ac6f6babeeb9e5d86c7` (`1,148,477 B`, `63` files, `88,311` selfhost LOC).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `8680b231d1b0bbc0416f6a8649d54f9ebae7bc7c2aeac6024eb24b293d02103d` (`1,476,792 B`), trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `b25f158604b473248e548857d6be3661ad71e3a2d8d8bbff103765cbd8b2537c` (`9,309,800 B`; `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`664.5 s`, `scripts/qualify.py --since v2026.6-3 --jobs 8`):**
  - Default conformance: **`11,717 / 11,719`** (`0` unexpected; all `3,961 / 3,961` upstream Goose `v2026.6` rows passing; only 2 documented frozen wasm32 `5e21f78e5a` rows).
  - Split-native conformance (`--native-units 3`): **`6,940 / 6,940`** (**100%**, `0` failures).
  - Memory64 conformance: **`4,773 / 4,779`** (`0` unexpected; 6 documented 32-bit capacity rows).
  - Native runtime checks: **`54`** steps ok.
  - Unit & host tests: **`254`** qualification unit tests ok (`skipped=9`), **`8 / 8`** `tests.test_native_c_codegen` + `tests.test_wasm_peephole` ok, **`10 / 10`** `host/rust` (`cargo +1.99.1 test`) ok, `host/wtime-aot-ffi` (`0` failed), `bench/readme_charts.py --check` ok, and plain upstream Goose `v2026.6 check selfhost/main.goose --stdlib stdlib` exit `0`.
  - Release smoke tests: `--version` (`goose-to-wasm v2026.6-4 (Goose v2026.6)`), `--check examples/sorting.goose`, native `--run`, Direct Wasm (`--run` + Node), `host/web/demo/demo.goose`, and self-hosted portable Wasm64 `goosew.wasm` (`10,138,261 B`, sha256 `443826f6962d52db7652698cef1495bb7b1a68ece9dd4f3cc9b024e2f0a690d7`) verified via `scripts/run_wasmtime.py`. [Qualification summary](qualification.json)
