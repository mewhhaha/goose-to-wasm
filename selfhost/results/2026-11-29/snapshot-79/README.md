# Snapshot 79 · 2026-11-29 (`v2026.4-10`)

The checked-in C bootstrap seed and Clang 23 PGO profile are frozen at the fixed point of the `v2026.4-10` release (`selfhost/driver.goose`: `GOOSE_TO_WASM_VERSION = "v2026.4-10"`, replacing Snapshot 78 `4549edaf…`, 2026-11-28).

Changes from Snapshot 78 to Snapshot 79:
- **Warning-bearing build cache replay (`1b056c7`):**
  - Records rendered warning diagnostics alongside the dependency manifest (keyed on diagnostic format and effective color mode) and replays stderr on validated `--cache-dir` hits, cutting unchanged warning-bearing Blot2 rebuilds from `1,582 ms` to `121 ms` under heavy load.
- **Upstream Goose sync to `96bc6e2d` (`a46d856`):**
  - Added bounded `os::read_file(path, offset, max, out) -> i64` (`gs_os_read_file_range`) across `stdlib/os.goose`, `stdlib-web/os.goose`, `native/read_file_range.h`, `host/file_range.rs` (`goose-wasmtime`, `goose-wtime`, `goose-wtime-aot`), `scripts/run_wasm.mjs`, `scripts/run_wasmtime.py`, and `host/web/{os.js,vfs.js}`.
  - Synced `stdlib/{std,math}.goose`, `stdlib-web/{std,math}.goose`, and `stdlib/upstream.json` to `96bc6e2d` (generic numeric formatting API consistency and GCC 16.2 `no-ipa-bit-cp` pragma).
  - Matched upstream relative composite equality and copied self-relative / forwarded dictionary view diagnostics with pinned fixtures in `tests/fixtures/upstream-96bc6e2d/`.
  - Raised native Linux soft main-thread stack limit to 64 MiB (`g_raise_main_stack`) and 128-byte aligned worker private allocations (`g_private_alloc`/`g_private_free`, guarded by `G_REGION_USABLE` in `native/threads.h`).
- **Resident `--watch`, x86 SHA-NI cache hashing, `.build` sidecars, and `fmt`/`lsp` (`a46d856`):**
  - Added resident `goosew --watch` (`selfhost/watch.goose`) reusing `171/172` parsed Blot2 modules via bulk `tokens`/`nodes` appends plus validated `.life`/`.isl` summaries (`368.2 ms` scalar / `517.9 ms` structural on `v2026.4-10` PGO, bit-exact).
  - Added runtime CPUID-detected x86 SHA-NI block compression (`native/compiler_sha.h`, hardened to pure `__get_cpuid`/`__get_cpuid_count` without `__builtin_cpu_supports`) cutting unchanged cached Blot2 rebuilds by `-56.1%` (`40.5 → 17.8 ms` unprofiled, `17.2 ms` PGO).
  - Added native `.build` C sidecar support (`--build-file`, `--include`) and `goosew fmt`/`format`/`lsp` delegation via `GOOSE_UPSTREAM` (`native/compiler_editor.h`, explicit `<wchar.h>` on Windows).
- **Release packaging & documentation (`v2026.4-10`):**
  - `selfhost/driver.goose`: bump `GOOSE_TO_WASM_VERSION` from `"v2026.4-9"` to `"v2026.4-10"`.
  - `.github/workflows/release.yml`, `.github/ISSUE_TEMPLATE/bug_report.yml`, `README.md`, `selfhost/README.md`: update release references to `v2026.4-10` and Snapshot 79.

| Item | Identity |
| --- | --- |
| Seed C | `c31260b54a70d7a038c0fd25d3c4bb6cd2d441740f7dc0cade8e66d21011ae8e` (`43,918,350 B`, fixed point from Snapshot 78's seed `4549edaf…`: stage 1 `5439f155…` → stage 2 = stage 3 `c31260b5…`) |
| Compressed seed | `seed.c.gz` (`6,936,940 B`, `a1cb73dd41f28327d2c939989146a1390b1bc2bb4c92904ce9ec74918871ba37`) |
| Profile | Clang 23, `x86_64-pc-linux-gnu`, data `10af2ef8ef12284a508c68a48eaec5af273ccd27b2e00c629fa50f11b0f9be29` (`1,112,848 B`, `3,404` functions) |
| Executable with profile | `a4105d82535f205c2963aa2d7f0d04330e66a72f46fbc2258d71de8a330d60ca` |
| Executable without profile | `c9c363cac706e0871cf04b73054e20bc94538d8a5ebc2ef1d3f55d4e26ebade1` |

**Profile.** Trained with the `_Exit`-wrapped instrumentation protocol (`-fprofile-instr-generate`, `-Wl,--wrap=_Exit`, Clang 23) using non-timed compiler workloads only: self-compiling `selfhost/main.goose` (`--target native -O2`, `--target wasm-direct --wasm-memory64 -O2`, `--target wasm-direct --wasm-memory64 --wasm-bundled-host -O2`, `--check`) plus 4 positive contract fixtures (`literal-parameters/adapt`, `root-struct/owner`, `slice-pool/spans` native, `defer/forms`) weighted 32 each. None of the timed benchmark programs or Blot2 snapshots was used in training.

**Public roots.** `scripts/bootstrap.py --verify` ran twice without caching: with defaults (`44.8 s`) and with explicit options (`46.3 s`). Both report `seed_matches_sources: true`, `fixed_point: true`, and `profile_used: true`, and both build `a4105d82…` (`goose-to-wasm v2026.4-10 (Goose v2026.4)`). [Explicit](bootstrap-explicit.json) · [Default](bootstrap-default.json)

**Qualification.** `scripts/qualify.py --output-dir build/qualify-release-v2026.4-10 --cache-dir /home/mewhhaha/src/goose-to-wasm/build/qualify-cache --baseline /home/mewhhaha/src/goose-to-wasm/build/bin/goosew` passed all stages in `146.9 s` using the profiled executable `a4105d82…` (`bootstrap` `45.9 s` uncached, `profile_used: true`, `10,790/10,801` conformance with `0` unexpected failures, `6,015/6,022` `conformance-native-units-3` split-unit native pass with `0` unexpected failures, `4,771/4,779` memory64 with `0` unexpected failures, `54/54` native checks, `10,061` equivalence comparisons against `a46d856` with `0` non-native diffs and only `2` expected `selfhost/main.goose` `native0`/`native2` C diffs from the version bump and cross-platform header hardening, and all `23` unit test modules (`196` tests) exit `0`). [Summary](qualification.json)
