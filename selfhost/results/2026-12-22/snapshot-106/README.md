# Snapshot 106 (`v2026.6-17`)

This release targets Goose `v2026.6`. It removes all legacy Rust `wtime` wrapper crates (`host/wtime-aot-ffi/`, `host/wtime-aot/`, `host/wtime/`, `native/compiler_wtime_aot.h`, `selfhost/aot-jobs/`) in favor of standalone `wtime` Goose Edition (`wtime-aot` and `wtime-goose`), refreshes the frozen `bootstrap/` seed with zero legacy FFI remnants, and trains a fresh atomic Clang 23 PGO profile.

## Changes since `v2026.6-16`

- **Remove legacy Rust `wtime` v0.14.0 wrappers and switch to `wtime` Goose Edition (`5b613d42`):**
  - Deleted `host/wtime-aot-ffi/`, `host/wtime-aot/`, `host/wtime/`, `native/compiler_wtime_aot.h`, and `selfhost/aot-jobs/` (`-7,265` lines).
  - Removed `gp_wtime_aot_emit` / `g_wtime_aot_emit` from `selfhost/codegen_c.goose`, `selfhost/codegen_c_split.goose`, `selfhost/optimizer.goose`, and `selfhost/driver.goose`.
  - Wired `selfhost/driver.goose` directly to standalone `wtime-aot` (`WTIME_AOT_BIN`, `PATH`, beside `goosew`, `../wtime/build/wtime-aot`) and `wtime-goose` (`WTIME_GOOSE_BIN`, `PATH`, `../wtime/build/wtime-goose.host.elf`), passing `--baseline` for `-O0` (`aot-x64`) and `--opt-size` for `-O1`, supporting `--runner wtime|wtime-aot|wtime-aot-fast`, and preserving speculative lifetime + AOT overlap in `gp_overlap_worker` with atomic `rename_file` publication and clean error rollback.
  - Updated `scripts/run_wtime_aot.py`, `bench/{benchmark,examples,langarena,langbench,selfhost_comparison}.py`, unit tests, and active documentation to drop `--backend rust` and legacy Rust `wtime` paths.
- **Version, seed, and PGO refresh:**
  - Bumped `GOOSE_TO_WASM_VERSION` to `v2026.6-17`, froze a fresh fixed-point C seed containing no references to `compiler_wtime_aot.h`, and trained a fresh atomic Clang 23 PGO profile.

## Bootstrap

Start from [Snapshot 105](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-16/bootstrap) with the new sources, Clang 23 and LLVM 23 on Linux x86-64.

```sh
r=$PWD/build/release106
.venv/bin/python selfhost/bootstrap.py --verify --cc clang-23 --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
.venv/bin/python scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata --preview-build "$r/preview" --output "$r/training"
```

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `262bbd6cdb157362b23a80ec5eec54424731f957aac270107fee0697507b4a67` with atomic Clang-23 profile SHA-256 `5465a38e0e32da6522c73424367de17521384f3f79d39141e3565625cb64118f`. The [release bootstrap](bootstrap-default.json) verified `fixed_point: true`, `profile_used: true`, and `seed_matches_sources: true` (`goosew` SHA-256 `d5e224031f061de815327411135908d18f5fc0856ad701226c708d2928e2d545`).

## Qualification

Pre-release CI on `5b613d42` ([`51099004244`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51099004244)) passed `qualify / qualify`, `differential / plan`, and `differential / compare (0)`, alongside `Deploy GitHub Pages` ([`51099004285`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51099004285)).

The [local qualification report](qualification.json) covers the frozen `v2026.6-17` seed and sources with `CC=clang-23` and `scripts/qualify.py --since v2026.6-16 --jobs 12 --cc clang-23`, plus output equivalence against the published `v2026.6-16` Linux x64 release binary (`aaf1af32...`):

| Check | Result |
|---|---|
| Standard contracts | 11,783 / 11,783 passed (0 failed) |
| Split-native contracts (3 units) | 6,986 / 6,986 passed (0 failed) |
| Memory64 contracts | 4,797 / 4,797 passed (0 failed) |
| Native runtime checks | 58 / 58 passed |
| Compiler output comparison vs `v2026.6-16` | 10,881 compared, 0 exit/diagnostic/Wasm diffs (2 expected `native0`/`native2` C diffs on `selfhost/main.goose` from removing `compiler_wtime_aot.h`; `-3.9%` total time `64.0 s → 61.483 s`) |
| `host/rust` Wasmtime unit suite | 11 / 11 passed |
| Local differential `expand` (`--seed 1`) | 160 / 160 passed, 0 disagreements |
| Staged 33-module qualification unit suite | 385 / 385 passed (`5` skipped; [unit-rerun.txt](unit-rerun.txt)) |
| Official `wtime-aot v0.18.34` self-build (`aeb051c4`) | Direct Wasm64 (`8.60 MB`, `c58b3e8d...`) and `aot-x64` (`14.07 MB`, `1f4aade9...` via `wtime-aot` `3926b79f...`) both reproduced reference `27b5d24d...` |

As in Snapshots 104 and 105, running the unit stage from the 4-level nested `build/release106/qualify/bootstrap/bin/goosew` path prevented CLI runner auto-discovery on 3 runner-lookup test methods (`8` subtests). Staging `goose-wasmtime`, `wtime-aot` (`v0.18.34`), `wtime-goose`, `run_wasm.mjs`, and `host/web` beside the compiler resolved all 8 with `385` tests passing and `0` failures ([unit-rerun.txt](unit-rerun.txt)).
