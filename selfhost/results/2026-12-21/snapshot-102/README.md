# Snapshot 102 (`v2026.6-13`)

Snapshot 102 builds on `v2026.6-12` with parallel compiler scheduling improvements, lifetime sparse-table compaction, Direct Wasm `-O2` codegen optimizations (`i32.rotl`/`i64.rotl`, wide unaligned byte-load fusion, and static immutable globals), and MIT licensing for original Goose-to-Wasm code (`d37225f1..b3825358`), while keeping full Goose `v2026.6` language parity and deterministic output.

## Key changes since `v2026.6-12`

- **Parallel scheduling, worker memory & SPMD parsing (`d37225f1`):** Eliminated overlap handoff stalls, worker THP storms, and SPMD parse overhead.
- **License clarification (`3eb3e7aa`):** Licensed original Goose-to-Wasm code under the MIT License while retaining upstream Apache 2.0 notices for the Goose runtime and derived components.
- **Lifetime sparse tables & parallel body analysis (`7fa6f715`):** Shrunk lifetime sparse tables and parallelized candidate body analysis.
- **Direct Wasm `-O2` codegen & prelude fixes (`b3825358`):** Added `i32.rotl`/`i64.rotl` rotate recognition (constant and variable counts), 2/4/8-byte little-endian and big-endian unaligned byte-load fusion, immutable static globals (`m.global_static`) skipping `_start` and `thread_spawn` wire copies with proper `cg_data` rehash sizing, `--wasm-outline` spliced-prelude `cg_local` fixes, and `tests/test_wasm_codegen_opts.py`.

## Bootstrap

1. Started from the [Snapshot 101 seed](https://github.com/mewhhaha/goose-to-wasm/tree/ec6200e42a47168a9ecab6ab55561b18cf140327/bootstrap) (`7ac5c100905234d97081189fdd1eee86b16914a4f9b9981cfce1647c714b433d`) with the `v2026.6-13` sources via `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir <scratch>/release102/from-prev`, verifying the 3-stage C fixed point (`4044d3ac... → 042529f7... == 042529f7...`).
2. Trained a fresh atomic-counter Clang 23 PGO profile via `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --preview-build <scratch>/release102/from-prev --output <scratch>/release102/training` and installed all six frozen files into `bootstrap/` with the 3-stage proof recorded in [seed.json](../../../../bootstrap/seed.json):
   - `parent_seed_c_sha256`: `7ac5c100905234d97081189fdd1eee86b16914a4f9b9981cfce1647c714b433d`
   - `stage1_c_sha256`: `4044d3ac886e9ff6797b7882b17fdd84acd57567f4c02b200df3d567fda7c2ac`
   - `stage2_c_sha256 == stage3_c_sha256 == c_sha256`: `042529f7fce4cac55cd1a497331ff652452c5e451b38b0c4547f947cae50a729`
3. Rebuilt from the installed seed with `python3 scripts/bootstrap.py --verify --cc clang-23` ([bootstrap-default.json](bootstrap-default.json)), producing `goose-to-wasm v2026.6-13 (Goose v2026.6)` (`executable_sha256`: `d89eeed480a6d3d3e9459805be8d61cac5b204ec334127b45ff706ea7496a16e`, `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`).

## Qualification

Ran `scripts/qualify.py` locally with Clang 23 against the published `v2026.6-12` Linux release baseline ([qualification.json](qualification.json)):

```sh
CC=clang-23 .venv/bin/python scripts/qualify.py --output-dir <scratch>/release102/qual102 \
  --since v2026.6-12 --baseline <scratch>/release102/v2026.6-12/goose-to-wasm-v2026.6-12-linux-x64/bin/goosew \
  --units-pass always --jobs 8
```

| Check | Result |
| --- | --- |
| Bootstrap (`--verify`, Clang 23 PGO) | Passed in 89.7 s (`042529f7...` 1-stage fixed point, byte-identical `d89eeed4...`) |
| Default contracts (`wasm-direct` + `native`) | 11,717 of 11,719 passed (0 unexpected; all 3,961 upstream rows passed) |
| Native with three program units | 6,940 of 6,940 passed (0 failed, 0 unexpected) |
| Memory64 contracts | 4,773 of 4,779 passed (0 unexpected) |
| Native runtime checks (`native/tests/check.py`) | All 54 steps passed |
| Output equivalence vs `v2026.6-12` | 10,730 cases compared, **0 exit-code differences**, 0 `check` diffs, 0 `wasm0` diffs; only 2 native diffs (`selfhost/main.goose` `native0`/`native2` from the version string) and 31 expected `wasm2` codegen diffs; total compile wall time dropped **81.647 s → 79.001 s (-3.2%)** |

The local `unit-tests` stage reproduced the pre-existing stale local `goose-wasmtime` (`env.frexp`/`env.gs_sin`/`--threads`) and missing-`wtime-aot`-on-`PATH` environment failures with 0 compiler regressions; the full unit-test and Rust host suites passed cleanly on GitHub Actions CI (`ci.yml`) on `b3825358` with a freshly built Wasmtime host. The two [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json) matched the existing lists with zero unexpected failures.
