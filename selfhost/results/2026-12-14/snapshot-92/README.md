# Snapshot 92 (`v2026.6-3`)

Release snapshot for `v2026.6-3` (on top of `v2026.6-2` / Snapshot 91), consolidating the compiler compilation-speed campaign, optional parallel Wasm/AOT compiler pipelines, and Direct Wasm lazy activation frames, SROA alias forwarding, and `br_table` dispatch.

## Highlights since `v2026.6-2` (Snapshot 91)

- **Compiler speedups across frontend, lifetime checking, optimizer, and Wasm emission (`221ce5d`..`233c2a2`):**
  - Growable private pool freelists in native runtime (`native/pools.h`), single-pass identifier interning, active local binding indexing, reused field lookups, scope-0 `CheckGlobalSlot` table, monotonic `any_linear_type` / `any_coro_fn` guards, and `checker_validation` active-kind bitmasks.
  - Major lifetime-checker reductions: fused prep pass, indexed holder searches, exact-key `ClassCallCache`, `contains_l1` and intra-replay `used_after` caches, stable-activation array lifetime reuse, sibling-branch shrink reuse, and zero-epoch core cleanups (`-35.0%` lifetime guest instructions vs `3542a91` alone, on top of the earlier `v2026.6-2 -> 3542a91` gains).
  - Compacted Wasm emission (`wasm.goose`, `codegen.goose`, `optimizer.goose`), batched byte writes, omitted unused publication calls, and inotify save-wait polish for `--watch`.
- **Direct Wasm lazy activation frames, SROA alias forwarding, and `br_table` dispatch (`a979626`):**
  - Dead `heap_mark` (`global 1`) elimination via prescan fixpoint, on-demand frame addressing, and deferred/lazy activation frames & region marks (`--wasm-outline` `frame_alloc` helper + top-level inline splice + direct `0x0f` returns) with `CG_ENC_LINE` fixups keeping `--watch` hot-splice SHA-256 bit-exact with cold builds.
  - Staged in-place `N_RECORD` lowering, SROA `const T&` alias forwarding, non-loop call-spill, bitmask range checks, guarded `br_table` dispatch, and packed `u16[:]` `CgPrescan.type_cache` memoization.
  - Shrinks the standalone portable Wasm64 `goosew.wasm` compiler binary from `12.39 MB` (`v2026.6-2`) to **`9.94 MB`** (`9,935,612 B`, **`-19.8%`**).
- **Optional parallel Wasm/AOT compiler pipelines & hosts (`5a2a724`..`0407c4b`):**
  - Optional parallel Wasm compiler (`selfhost/wasm-jobs/`) running lifetime checks, Wasm emission, and body finalization concurrently across ordinary Goose workers on `wtime-aot` and V8 (`--worker-arrays`), plus direct private-region transfer of large Wasm64 worker arguments.
  - Optional native Goose AOT worker (`selfhost/aot-jobs/`) overlapping lifetime checks with `wtime-aot` Linux x64 code generation, opt-in `FastCompile` host (`host/wtime-aot/`), and V8 batching for independent builds.
- **Low-contention self-build & reference benchmarks (`bf41a76`, [report](../../../bench/results/2026-12-13/frame-dispatch/README.md)):**
  - Pinned self-build vs upstream Goose `v2026.6` + Clang (`260.51 s`): **`0.393 s`** Direct Wasm64 (**`664×`** faster) and **`0.838 s`** native Linux x64 via `wtime-aot` v0.14.0 (**`311×`** faster), with all three outputs rebuilding the exact same Wasm64 compiler byte for byte.
  - 56-build Wasm64 reference suite (`8` quiet runs each): **`0.455 s`** native 8-job, **`0.628 s`** FastCompile 3-job (`240 ms` lifetime, `11 ms` worker launch; `-41%` startup instructions / `-22%` full-build instructions vs regular `wtime-aot`), **`0.719 s`** regular `wtime-aot` 3-job, **`0.898 s`** V8 3-job, and **`0.509 s`** prepared `wtime-aot` 3-job.

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `b4a3204a4501d580a107791e6bc0a33472b2fada2b81f5588b858c153e691651` (`45,463,516 B` C, `8,908,664 B` gzipped, `compressed_sha256` `a92f40ded135057f255480dbe627b89382077a4a695ced9632df1fa8dc0ed8d6`; stage 2 = stage 3 from Snapshot 91 `3b355f158f27...`; `fixed_point: true`, `seed_matches_sources: true`). Source bundle `bootstrap/sources.tar.gz`: `bf296a9ad82db782794d41ba1dc05734b82b9fcdd58e3e1eebccfceebb198775` (`1,135,004 B`, `63` files, `87,272` selfhost LOC).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `79adf790ba1695f28b267d24720b6544ed9ee1d9143ecedf4e252333e8fa6b9b` (`1,450,608 B`), trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `1afb280f6b8032fa4bf3842bbfdd81c68946d5f5ddc5a5eb652cce5576f8d54e` (`8,885,688 B`; `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`595.5 s`, `scripts/qualify.py --since v2026.6-2 --jobs 8`):**
  - Default conformance: **`11,717 / 11,719`** (`0` unexpected; all `3,961 / 3,961` upstream Goose `v2026.6` rows passing; only 2 documented frozen wasm32 `5e21f78e5a` rows).
  - Split-native conformance (`--native-units 3`): **`6,940 / 6,940`** (**100%**, `0` failures).
  - Memory64 conformance: **`4,773 / 4,779`** (`0` unexpected; 6 documented 32-bit capacity rows).
  - Native runtime checks: **`54`** steps ok.
  - Unit tests: **`253`** ok (`skipped=3`), plus **`8 / 8`** `tests.test_native_c_codegen` + `tests.test_wasm_peephole`, **`10 / 10`** `host/rust` (`cargo +1.99.1 test`) tests ok, and plain upstream Goose `v2026.6 check selfhost/main.goose --stdlib stdlib` exit `0`.
  - Release smoke tests: `--version` (`goose-to-wasm v2026.6-3 (Goose v2026.6)`), `--check examples/sorting.goose`, native `--run`, Direct Wasm (`--run` + Node), `host/web/demo/demo.goose`, and self-hosted portable Wasm64 `goosew.wasm` (`9,935,612 B`, sha256 `22e128050fbefe3afe65292e64e8a75ba437dfedf5636eed04dd7fe29aeaa99a`) verified bit-exact via `scripts/run_wasmtime.py`. [Qualification summary](qualification.json)
