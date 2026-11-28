# Snapshot 78 · 2026-11-28 (`v2026.4-9`)

The checked-in C bootstrap seed and Clang 23 PGO profile are frozen at the fixed point of the `v2026.4-9` release (`selfhost/driver.goose`: `GOOSE_TO_WASM_VERSION = "v2026.4-9"`, replacing Snapshot 77 `8056c33f…`, 2026-11-28).

Changes from Snapshot 77 to Snapshot 78:
- **Compile-time performance (`9827f0f`):**
  - ARX cache identity (`--cache-dir` warm hits on `selfhost/` `-55.6%`, `53.4 → 23.7 ms`), parallel `.life` hit validation (`-25%` to `-28%`), and frontend typechecking speedups (`-13%` to `-19%`: O(1) extras/specializations and scratch body re-parse), cutting edited `selfhost/` builds by `-21.8%` to `-23.4%` and edited Blot2 builds by `-14.1%` to `-21.7%`.
- **Per-island incremental lifetime cache `is_*.isl` (`81b6468`):**
  - Caches settled per-island / per-SCC lifetime summaries on disk so structural ref-bearing edits that miss the whole-program `.life` certificate reuse unchanged islands, cutting Blot2 structural-edit lifetime analysis by `4.87×–5.29×` (`-61.1%` to `-64.6%` total compile time, `1.13–1.30 s` end-to-end with `goose-wtime-aot --inc-cache`) and `selfhost/` structural edits by `-45.7%` to `-49.8%`.
- **`gs_os_realpath` host & C backend support + `wtime v0.1.17` lock sync:**
  - Added `gs_os_realpath(path: const u8[:], out: u8[:]) -> i64` across `selfhost/codegen_c.goose` (`g_os_realpath`), `scripts/run_wasm.mjs`, `scripts/run_wasmtime.py`, `host/rust/src/host.rs`, `host/wtime/src/main.rs`, and `host/wtime-aot/src/main.rs` with NUL-byte rejection and strict `< capacity` bounds, tested across native C (`-O0`, `-O2`, split-unit `--jobs 3`) and Wasm32/Wasm64 on all five Wasm hosts (`tests/test_wtime_host.py::GsOsRealpathTests`), while keeping `stdlib/os.goose` and vendored `native/runtime/` faithful to plain upstream Goose.
  - Synced `host/wtime/Cargo.lock` and `host/wtime-aot/Cargo.lock` to `wtime v0.1.17` (`8a33097`), and added `tests.test_incremental_cache` to `scripts/qualify.py`.
- **Release packaging & documentation (`v2026.4-9`):**
  - `selfhost/driver.goose`: bump `GOOSE_TO_WASM_VERSION` from `"v2026.4-8"` to `"v2026.4-9"`.
  - `.github/workflows/release.yml`, `.github/ISSUE_TEMPLATE/bug_report.yml`, `README.md`, `selfhost/README.md`: update release references to `v2026.4-9` and Snapshot 78.

| Item | Identity |
| --- | --- |
| Seed C | `4549edaff50080156550a57fe9020e7b1c6774171a88da14b191a44b95d7da63` (`43,636,702 B`, fixed point from Snapshot 77's seed `8056c33f…`: stage 1 `e4160da4…` → stage 2 = stage 3 `4549edaf…`) |
| Compressed seed | `seed.c.gz` (`6,896,382 B`, `265f93c506fad42166c32a9558d93e5de988657585935fd0b7264497dec92720`) |
| Profile | Clang 23, `x86_64-pc-linux-gnu`, data `d86865cc38a0efa5af83c3909100e854440c057a5ed980adddc98efc23a91c62` (`1,103,384 B`, `3,356` functions) |
| Executable with profile | `d8991f25f1110d22885a291cde6279e39301318f669329dadd36866744dddec2` |
| Executable without profile | `cc9af61cf22b87bd1df10d1d8f9977fedea86e6d054bb6ec895ba3bbc5267bd2` |

**Profile.** Trained with the `_Exit`-wrapped instrumentation protocol (`-fprofile-instr-generate`, `-Wl,--wrap=_Exit`, Clang 23) using non-timed compiler workloads only: self-compiling `selfhost/main.goose` (`--target native -O2`, `--target wasm-direct --wasm-memory64 -O2`, `--target wasm-direct --wasm-bundled-host -O2`, `--check`) plus 4 positive contract fixtures (`literal-parameters/adapt`, `root-struct/owner`, `slice-pool/spans` native, `defer/forms`) weighted 32 each. None of the timed benchmark programs or Blot2 snapshots was used in training.

**Public roots.** `scripts/bootstrap.py --verify` ran twice without caching: with defaults (`87.2 s`) and with explicit options (`89.0 s`). Both report `seed_matches_sources: true`, `fixed_point: true`, and `profile_used: true`, and both build `d8991f25…` (`goose-to-wasm v2026.4-9 (Goose v2026.4)`). [Explicit](bootstrap-explicit.json) · [Default](bootstrap-default.json)

**Qualification.** `scripts/qualify.py --output-dir build/qualify-release-v2026.4-9-clean --cache-dir /home/mewhhaha/src/goose-to-wasm/build/qualify-cache --baseline /home/mewhhaha/src/goose-to-wasm/build/bin/goosew` passed all stages in `2,019.8 s` using the profiled executable `d8991f25…` (`bootstrap` `64.8 s` uncached, `profile_used: true`, `10,790/10,801` conformance with `0` unexpected failures, `6,015/6,022` `conformance-native-units-3` split-unit native pass with `0` unexpected failures, `4,771/4,779` memory64 with `0` unexpected failures, `54/54` native checks, `10,061` equivalence comparisons with `0` non-native diffs and `2,842` expected `native0`/`native2` C diffs from adding `g_os_realpath`, all `23` unit test modules (`190` tests) exit `0` including `tests.test_incremental_cache` and `tests.test_wtime_host` with `GsOsRealpathTests` against `wtime v0.1.17`). [Summary](qualification.json)
