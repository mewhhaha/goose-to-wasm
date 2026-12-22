# Snapshot 105 (`v2026.6-16`)

This release targets Goose `v2026.6`. It promotes pooled multi-memory Direct Wasm and sparse Wasm64 AOT stack defaults, lands the multi-batch compiler compilation speedup campaign, bounds Wasmtime multi-memory reservations, addresses all pre-release audit findings, and refreshes the compiler version, bootstrap seed, and Clang 23 PGO profile.

## Changes since `v2026.6-15`

- **Wasm data stack defaults (`db4b96a4`, `7588fbfd`, `0f003f3a`, `7fe919c0`, `d2e72751`, `8a5597e5`):** Direct Wasm now defaults to pooled Wasm 3.0 multi-memory data stacks (`--portable`), allowing data stacks to grow on demand without a region profile and shrinking the 82k-LOC Direct Wasm64 self-build by `14.0%` (`10.01 MB → 8.60 MB`). Wasm64 AOT (`--target aot-x64` / `aot-aarch64 --wasm-memory64`) defaults to sparse stacks (`--wasm-sparse-stacks`), shrinking the self-hosted x64 executable by `14.9%` (`19.12 MB → 16.26 MB`). Indirect native store aliases are scoped to their generated helper (`8a5597e5`).
- **Compiler compilation speedups (`96ca7cba`, `4710c372`, `0acda956`):**
  - Shrunk checker/optimizer tables (`CheckScope` `160→104 B`, symbol-indexed `reparse_body_*` and `fn_to_idx`, `u16 fn_meta` with `OPT_META_NEVER_INLINE`, removed `o.node_remap`, `F_INLINED_PARAM` tag), watch-gated mutation views and dead effects, linear-type guards, cached `check_in_generic`, `N_INTEGER` binary and monomorphic `check_call` fast paths, and `p.has_optional_operand` / `p.has_unsafe_ref_cast` AST flags.
  - Parallelized lean Direct Wasm prescan (`CG_SCAN_REGION_ZERO`, `cg_scan_region2`, AST-span weight-balanced buckets, frequency-ordered dispatch, parallel `header_pure` and `no_print`, compact `CgSlot`, slot-before-symbol `cg_expr_name`, per-function `CG_REQ_ABORT`/`CG_REQ_DATA` dedup, single-copy `strip_g3`) and optimized Lifetimes hot paths (L2-resident 32 B `LifeAtomL1`, cache-line-packed `LifeShrinkClean`, lazy `heads` zeroing, 2/3-element miss-proof caching, fast-path `N_EXPR_STMT`/`N_GUARD`, inert-node pruning).
  - Restored all-thread `MADV_HUGEPAGE` after the 512 KiB prefix in `selfhost/compiler_regions.c`, recovering `40–95 ms` on Ubuntu 24.04 `madvise` EPYC guests (documented with preserved rejected artifacts in [the six-runner benchmark report](../../../../bench/results/2026-12-22/self-build-0acda956/README.md)).
- **Pre-release audit fixes (`34aa3818`):**
  - Restored `i64` `frame_offset`/`spill_offset` in `CgSlot` (`40 B` struct) to prevent `> 2 GiB` Wasm64 frame-offset truncation.
  - Forwarded `has_optional_operand` and `has_unsafe_ref_cast` through `driver_emit_cloned_opt`, `WatchSession`, and optional `wasm-jobs`/`aot-jobs` emission workers, with live-AST fallback on patched watch edits.
  - Bounded Wasmtime per-memory reservations for multi-memory modules (`memory_count > 1`) in `host/rust/src/run.rs` and `scripts/run_wasmtime.py`, keeping pooled Wasm64 modules well within the differential harness's 2 TiB `RLIMIT_AS` cap.
  - Passed `--wasm-fixed-regions` for `selfhost/wasm-jobs/build.py --v8`, hardened cgroup `memory.max` error handling in `selfhost/compiler_regions.c`, and added multi-threaded worker coverage in `tests/compiler_regions.c`.

## Six-runner self-build benchmark (`0acda956`)

Across six four-vCPU GitHub Actions runners ([full report](../../../../bench/results/2026-12-22/self-build-0acda956/README.md), workflow [`51050286234`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51050286234)) compiling the frozen 82,100-line `aeb051c4` compiler at `-O2`:

- **Direct Wasm64 (`--jobs auto`):** `219.4–231.8 ms` (**1,146–1,173×**) on `EPYC 9V45`, `267.4 ms` (**1,445×**) on `EPYC 9V74`, and `307.3–322.3 ms` (**1,601–1,645×**) on `EPYC 7763` (`--jobs 1`: `326.1–496.3 ms`, **738–1,048×**).
- **`goosew` + `wtime-aot`:** `1.07–1.77 s` (**239–293×**) with `--wasm-stack-reserve 256M`.
- **`goosew` + Clang:** `24.27–52.80 s` (**9.7–10.7×**) vs same-host upstream Goose `v2026.6` (`257.23–516.44 s`).

## Bootstrap

Start from [Snapshot 104](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-15/bootstrap) with the new sources, Clang 23 and LLVM 23 on Linux x86-64.

```sh
r=$PWD/build/release105
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata --preview-build "$r/preview" --output "$r/training"
```

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `0a17070b9f43a5fb81170929fdff386765e8e1c904f5f48575c7cff1e63b98ff` with atomic Clang-23 profile SHA-256 `64e2f7c4dc715f8a021f16e80ebb95037040449fc9fb721eefc55263610d3991`. The [release bootstrap](bootstrap-default.json) verified `fixed_point: true`, `profile_used: true`, and `seed_matches_sources: true` (`goosew` SHA-256 `9f00015b2e67a38868a64d5b44763088ea2f57acc1b64c75b7fa61453cf4a512`).

## Qualification

Pre-release CI on `34aa3818` ([`51060503678`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51060503678)) passed `qualify / qualify`, `differential / plan`, and `differential / compare (0)` (including `controls/1`), alongside `Deploy GitHub Pages` (`51060503595`).

The [local qualification report](qualification.json) covers the frozen `v2026.6-16` seed and sources with `CC=clang-23` and `scripts/qualify.py --since v2026.6-15 --jobs 12 --cc clang-23` against the published `v2026.6-15` Linux x64 binary:

| Check | Result |
|---|---|
| Standard contracts | 11,783 / 11,783 passed (0 failed) |
| Split-native contracts (3 units) | 6,986 / 6,986 passed (0 failed) |
| Memory64 contracts | 4,797 / 4,797 passed (0 failed) |
| Native runtime checks | 58 / 58 passed |
| Compiler output comparison vs `v2026.6-15` | 10,881 compared, 0 exit/diagnostic diffs (789 expected `wasm2` diffs from pooled multi-memory default; `-4.4%` total time `195.03 s → 186.41 s`) |
| `host/rust` Wasmtime unit suite | 11 / 11 passed |
| Local differential `expand` (`--seed 1`) | 160 / 160 passed, 0 disagreements |
| Staged 33-module qualification unit suite | 393 / 393 passed (`11` skipped; [unit-rerun.txt](unit-rerun.txt)) |

As in Snapshot 104, running the unit stage from the 4-level nested `build/release105/qualify/bootstrap/goosew` path prevented CLI runner auto-discovery on 3 runner-lookup test methods (`7` subtests). Staging `goose-wasmtime`, `goose-wtime-aot`, `run_wasm.mjs`, `host/web`, and `libgoose_wtime_aot.so` beside the compiler resolved all 7 with `393` tests passing and `0` failures ([unit-rerun.txt](unit-rerun.txt)).
