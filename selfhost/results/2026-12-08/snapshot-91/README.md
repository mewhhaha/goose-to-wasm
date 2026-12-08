# Snapshot 91 | v2026.6-2

Snapshot 91 freezes the verified fixed-point C seed and Clang 23 PGO profile for **`v2026.6-2`**, upgrading Node (`scripts/run_wasm.mjs`) and browser (`host/web`) multi-instance Direct Wasm threading with automatic `SharedArrayBuffer` queue transport and bidirectional zero-copy `ArrayBuffer` transferables (zero `.wasm` binary or ABI changes), updating documentation, and documenting the upstream `GrowOnlyShrinkAt` bottleneck (`aardappel/goose#502`).

## Highlights since `v2026.6-1` (Snapshot 90)

- **Automatic `SharedArrayBuffer` queue transport & bidirectional zero-copy transferables in JS thread hosts (`b258fee`):**
  - Exact same Direct Wasm `.wasm` binaries and isolated per-worker linear memories (no Wasm Threads flag required).
  - `SabQueuePool` (`host/web/threads.js`) automatically activates whenever `SharedArrayBuffer`, `Atomics.wait`, and `Atomics.waitAsync` are available (always in Node `worker_threads` and in COOP/COEP browsers; disableable via `sharedQueue: false` or `GOOSE_SHARED_QUEUE=0`). Workers run `qput`/`qget`/`qpoll`/`qlimit` synchronously via `Atomics.wait`/`Atomics.notify` with direct Wasm-memory ↔ SAB copies; the main thread runs non-blocking fast paths synchronously and suspends via `Atomics.waitAsync` + JSPI only on empty queues (with a bounded timer keepalive for Node's libuv loop).
  - Fatal `exit()`/`abort()` wakes blocked workers immediately via the SAB header, and queues exceeding SAB slot or key capacity spill atomically in strict FIFO order to the coordinator RPC queue.
  - Non-COOP/COEP fallback & RPC paths forward zero-copy `ArrayBuffer` transfer lists in both directions (request and `handle.reply(msg, transfers)`) while safely copying pooled Node `Buffer` views.
  - Measured on frozen `queue_pipeline.goose` (Node `v26.13.1`, Ryzen 7 7800X3D): `10,000 × 1 KiB` at 4t drops from `123.0 ms` → **`70.2 ms`** default / **`82.6 ms`** `--no-liftoff` (`host/web`: `171.2 ms` → **`92.3 ms`** default / **`121.5 ms`** `--no-liftoff`); `50,000`-transfer steady state drops from `439.8 ms` → **`122.3 ms`** (~`5.7×` pure IPC, ~`750k pkt/s`).
  - Verified `36/36` `upstream/threads/*` contracts across SAB, transferable fallback, and forced 2-slot spill-to-RPC modes, plus new regression suites in `tests/test_wasm_threads.py`.
- **Documentation & upstream diagnostics (`c41d537` + release doc updates):**
  - Documented upstream Goose's `GrowOnlyShrinkAt` slowdown on flattened `selfhost_mt.goose` (`aardappel/goose#502`, verified on both `v2026.5` and `v2026.6`) in `bench/results/2026-12-08/selfhost-threads/README.md` and `README.md`.
  - Updated `README.md`, `host/web/README.md`, `docs/GUIDE.md`, `docs/TARGET.md`, and `docs/FEATURES.md` to document multi-instance Direct Wasm threading, automatic SAB queue transport + zero-copy transferable fallback, and `36/36` `upstream/threads/*` coverage.

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `3b355f158f27ec39bc903dbbeb362570d4fe795a68d451a73f079834d45057a3` (`41,219,617 B` C, `8,107,509 B` gzipped; stage 1 = stage 2 from Snapshot 90; `fixed_point: true`, `seed_matches_sources: true`). Source bundle `bootstrap/sources.tar.gz`: `19e6e54cadb423e300ef6cdbd3ed6b0bd7ef6b2b06c7d84fe405da3ee674667c` (`1,075,209 B`, `63` files, `81,966` selfhost LOC).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `c00aa678e7fb1cfe22a66558f5b61f386c475a2ccfa758ffdeda0a640de4d56d` (`1,344,952 B`), trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `8675a678e0b064b30a047c7fd93598577b54f4e71935e226a60dd4a685a7e913` (`8,619,568 B`; `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`194.9 s`, `--baseline build/baselines/v2026.6-1/goosew --since v2026.6-1 --jobs 8`):**
  - Default conformance: **`11,717 / 11,719`** (`0` unexpected; all `3,961` upstream Goose `v2026.6` rows passing; only 2 documented frozen wasm32 `5e21f78e5a` rows).
  - Memory64 conformance: **`4,773 / 4,779`** (`0` unexpected; 6 documented 32-bit capacity rows).
  - Equivalence vs `v2026.6-1`: **`10,721` compared, `0` differing (`differing: 0`)**.
  - Native runtime checks: **`54`** steps ok.
  - Unit tests: **`244`** ok (`skipped=2`, including expanded `tests.test_wasm_threads` and `tests.test_web_stdlib`), plus **`4 / 4`** `tests.test_native_c_codegen`, **`8 / 8`** `host/rust` (`cargo +1.99.1 test`) tests ok, `36/36` `upstream/threads/*` across Node SAB / transferable fallback / forced 2-slot spill modes, and plain upstream Goose `v2026.6 check selfhost/main.goose` exit `0`.
  - Release smoke tests: `--version` (`goose-to-wasm v2026.6-2 (Goose v2026.6)`), `--check examples/sorting.goose`, native `--run`, Direct Wasm (`--run` + Node), `host/web/demo/demo.goose`, and self-hosted portable Wasm64 `goosew.wasm` (`12,390,934 B`, sha256 `74d20195441c0da6bf48ec5e27b9d53080c4b7795ea9cb7f377acf4002dd32fd`) verified bit-exact via `scripts/run_wasmtime.py`. [Qualification summary](qualification.json)
