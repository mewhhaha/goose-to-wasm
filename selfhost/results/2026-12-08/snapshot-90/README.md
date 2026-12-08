# Snapshot 90 | v2026.6-1

Snapshot 90 freezes the verified fixed-point C seed and Clang 23 PGO profile for **`v2026.6-1`**, bringing full **upstream Goose `v2026.6`** (`052dc6ff8d749decc0346ee1bb73dc2772385115`) parity across Native C and Direct Wasm (`wasm32` and `--wasm-memory64`), **runtime-agnostic multi-instance Direct Wasm multithreading**, and the **4-pillar compilation-speed campaign** (`5–11 ms` resident `--watch`/`--daemon`, faster cold lifetimes, content-addressed `--c-split-dir` + `c-obj` caching, and in-process `wtime-aot` caching).

## Highlights since `v2026.5-4` (Snapshot 89)

- **Full upstream Goose `v2026.6` (`052dc6ff`) parity (`76bdbbf`, `656d30d`, `c8fece9`, `cc6175b`):**
  - **§7.16 Stackless coroutines (`coro fn`):** `coro fn` declarations (`yield T`, `resume T`), `yield expr? [as pat]`, `resume(frame[, ans])`, `result(frame)`, nested `coro fn` frame embedding, R1–R8 suspension/borrow/liveness checks, debug `0xA5` frame scribbling, `GS_E_CORODONE`/`GS_E_COROSTATE`/`GS_E_COROANSWER` traps, and structured hierarchical resume dispatch across both Native C and Direct Wasm (`wasm32` & `--wasm-memory64`, including `coro` + `linear` / `slot_pool` / `thread_fn`).
  - **§5.5 Linear handles:** `linear` types, `trusted fn`, `take`/`replace`, `holds_linear<T>`, local growable-array scope-exit empty checks, and linear `slot_pool` (`take`/`take_with`/`release`/`release_all`).
  - **Core `v2026.6` & stdlib/runtime:** `const assert cond, "msg";` (§6.5), checked `.index_of(r, msg)` (§3.3), 64-bit limb ops (`mul_hi`/`mul_wide`/`add_carry`/`sub_borrow` lowered natively and inline on Direct Wasm), frame-relative offset fixes, synced `stdlib/` & `native/runtime/`, `+195` new upstream conformance tests (`11,717 / 11,719` total, `3,961 / 3,961` upstream `v2026.6` rows, `0` unexpected), `127` inventoried capabilities (`0` errors), and `tests/test_v2026_6.py`.
- **Multi-instance Direct Wasm multithreading (`2fe991e`, `9ac3351`, `1db54b2`, `8ab76c5`):**
  - Every `thread_fn` worker executes in its own fresh Wasm instance and private linear memory (zero Wasm Threads / `SharedArrayBuffer` required), with 7 `"goose"` imports and 2 exports emitted only for threaded modules (`0`-byte overhead for single-threaded modules).
  - Supported across `host/rust` (`goose-wasmtime`), `host/wtime-aot`, safe-Rust `host/wtime`, Node (`scripts/run_wasm.mjs`), and browser Web Workers + JSPI (`host/web/threads.js`), including worker region-profile merging and large-packet scratch reservation (`8ab76c5`).
- **4-Pillar compilation-speed campaign (`8ae9e02..78bed03`):**
  - Resident `--watch` and local Unix-socket `--daemon` with directory `inotify`, O(edited-fn) frontend patching, Tier-1 incremental lifetimes, and bit-exact Wasm hot-splice (`1.7–6.6 ms` on `selfhost`, `3.3–11.2 ms` on `squid-lang`).
  - Modular bottom-up lifetime summaries, selective SCC parallelism, and 64B hot/cold `LifeRoot` split.
  - Content-addressed `--c-split-dir` + `c-obj` caching, `lld` linking, and in-process `libgoose_wtime_aot` FFI + AOT ELF caching.

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `d39acdcee63a5005838f324441d4f82e28362505ee5f1f8eb96dbc60e22a4892` (`41,219,617 B` C, `8,107,509 B` gzipped; stage 1 `c55667ce61c3…`, stage 2 = stage 3; `fixed_point: true`, `seed_matches_sources: true`). Source bundle `bootstrap/sources.tar.gz`: `8f10c3d14c1d9b1b8a3c3a3a4920dea9f0984e657417b18fe53a5aab28cd99f9` (`1,075,209 B`, `63` files, `81,966` selfhost LOC).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `89b9783e845816f1d5222927d1920c94dc39151503f2dd86fb6a6d2a1f944532` (`1,344,952 B`), trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `a258556a2b60a516654de9883a9d25c84e821105d726e58cf45e3fb1182c2313` (`8,594,952 B`; `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`138.1 s` warm cache, `--baseline build/baselines/v2026.5-4/goosew --since v2026.5-4 --jobs 8 --units-pass always`):**
  - Default conformance: **`11,717 / 11,719`** (`0` unexpected; **`3,961 / 3,961`** upstream Goose `v2026.6` rows passing; only 2 documented frozen wasm32 `5e21f78e5a` rows).
  - 3-unit split-native conformance: **`6,940 / 6,940`** (**100.00%**, `0` failures).
  - Memory64 conformance: **`4,773 / 4,779`** (`0` unexpected; 6 documented 32-bit capacity rows).
  - Native runtime checks: **`54`** steps ok.
  - Unit tests: **`241`** ok (`skipped=2`, including `tests.test_v2026_6` and `tests.test_wasm_threads`), plus **`4 / 4`** `tests.test_native_c_codegen`, **`8 / 8`** `host/rust` (`cargo +1.99.1 test`) tests ok, and plain upstream Goose `v2026.6 check selfhost/main.goose` exit `0`.
  - Release smoke tests: `--version` (`goose-to-wasm v2026.6-1 (Goose v2026.6)`), `--check examples/sorting.goose`, native `--run`, Direct Wasm (`--run` + Node), `host/web/demo/demo.goose`, and self-hosted portable Wasm64 `goosew.wasm` (`12,390,934 B`, sha256 `2e66763d354f…`) verified bit-exact via `scripts/run_wasmtime.py`.
  - Equivalence vs `v2026.5-4`: `10,721` compared, **`0` `wasm0` diffs**, **`0` `stdout` diffs**; `87` expected `1 → 0` exit transitions (baseline `v2026.5-4` predates `v2026.6` `trusted fn` / `linear` / `const assert` in `stdlib/slot_pool.goose`), `2,848` expected native C diffs (`1,424` `native0`, `1,424` `native2` from `v2026.6` runtime & `compiler_parallel.h` updates), `28` `wasm2`, and `274` `check` diagnostic diffs. [Qualification summary](qualification.json)
