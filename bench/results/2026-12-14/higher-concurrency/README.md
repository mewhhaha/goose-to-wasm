# Higher-concurrency compilation scaling: dual native pools, 16-core `auto`, `--target c` & `aot-aarch64` overlap, deferred validation, and multi-worker portable Wasm64 emission

This batch improves multi-core and high-concurrency scaling on branch `perf/higher-concurrency` (`dee4432`) on top of `origin/main` (`e6ace93`, PR #20):

1. **Dual independent native thread pools, 16-core `--jobs auto`, and `--target c` / `aot-aarch64` overlap (`baa7a0b`):**
   - `native/compiler_parallel.h` replaces the single global thread pool with two independent pools (`g_cpools[2]`) routed by TLS `g_cpool_id` so the overlap worker (`Pool 1`) never serializes against frontend parallel prep (`Pool 0`), and raises `g_cpool_default_jobs()` from `8` to `16` logical CPUs.
   - `host/wtime-aot-ffi/src/lib.rs` and `native/compiler_wtime_aot.h` generalize speculative AOT preparation (`goose_wtime_prepare_opt`) across both `aot-x64` and `aot-aarch64`, reusing `WtimeAotSession`'s cached Rayon pool and optional incremental cache.
   - `selfhost/driver.goose` and `selfhost/codegen_c.goose` extend speculative native overlap to `--jobs >= 2`, `--target c` (with provenance-invariant `cc_local_initialized` and static-global verification), and `--target aot-aarch64`.
2. **Parallel lifetime prep fusion (`e81f7dd`):**
   - `selfhost/checker_lifetimes.goose` fuses `LifeBodyCol` collection into parallel `life_prep_rest_chunk` (`mode == 3`, eliminating the redundant `mode == 2` walk) and raises the `life_prepare_modular` tiny-wave threshold from `16` to `128`.
3. **Multi-worker work-stealing portable Wasm64 streaming emission (`a6ae87d`, `dee4432`):**
   - `selfhost/wasm-jobs/finalize.goose` and `selfhost/wasm-jobs/pipeline.patch` replace the single `Worker-1` + `Fin-0` setup with `K = min(cg_split_budget, 4)` identical work-stealing `cg_cs_worker` threads plus a flat POD out-of-order replay buffer.
   - Wasmtime AOT builds enable multi-worker streaming under `--jobs auto` (`eff_jobs = min(hw, 6)` for `p.nodes.len >= 32768`), while `--v8` builds (`selfhost/wasm-jobs/build.py`) keep `--jobs auto` on `Emit-0` alone to avoid Node/V8 per-worker isolate startup overhead (explicit `--jobs >= 3` still fans out on V8).
4. **Deferred overlap validation, zero-copy overlap text/tokens, and tuned dual-pool split (`e454481`):**
   - `selfhost/driver.goose` defers `check_validate_parallel` into `Pool 1` (`gp_overlap_worker`, preserving exact serial diagnostic order on fallback), borrows immutable `text`, `sources`, and `tokens` directly without copying, and drops 7 unused buffer copies — cutting peak RSS by `32–50 MiB` at `j = 4..16, auto`.
   - Tunes non-AOT dual-pool split (`back_jobs <= 4`, `front_jobs = j - back_jobs`) and uses `p.jobs * 2` Wasm emission buckets at `j >= 4` (`selfhost/codegen.goose`) for finer dynamic load balancing.

## Environment & Methodology

- **Host:** AMD Ryzen 7 7800X3D (8 cores / 16 logical CPUs), `Linux-7.3.8-1-cachyos-x86_64`.
- **Toolchains:** `clang version 23.1.5` (`-std=gnu11 -O2` single-unit frontend PGO `-fprofile-instr-use`, identical 8-workload training via `scripts/train_bootstrap_profile.py`), `rustc 1.96.0-nightly`, Node.js `v26.13.1`, pinned `goose-wtime-aot` and `libgoose_wtime_aot.so`. All digests are recorded in [`tools.json`](tools.json).
- **Workloads:**
  - Frozen `origin/main` (`e6ace93`) `selfhost/main.goose` (`10,211,963 B` Wasm64 output, SHA-256 `470b6748f9370ce9...`) for native `--check`, `wasm-direct`, `--target c`, `aot-x64`, and all portable Wasm64 benchmarks.
  - Frozen large standalone pure-Goose application (`502` functions, `200,085` AST nodes, `772,918 B`, SHA-256 `8be17d81735c37ee...`, zero host-only `os_*` imports) for `aot-aarch64`.
- **Protocol:** 5 interleaved fresh-process rounds (`before/after` alternating order each round) after 1 unmeasured warmup pair, with `GOOSEW_DAEMON=0`, exact `os.wait4` CPU/RSS accounting, and SHA-256 output verification on every run.

## Headline Concurrency Scaling Results

### 1. Native `--target c -O2` (`native.json`, frozen `selfhost`)

| `--jobs` | `origin/main` PGO | `perf/higher-concurrency` PGO | Speedup | Wall delta | CPU/wall (B → A) | Peak RSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1` | `546.9 ms` | **`537.6 ms`** | `1.017×` | `-9.3 ms` | `1.00× → 1.00×` | `550.3 → 550.9` |
| `2` | `486.9 ms` | **`414.9 ms`** | **`1.173×`** | **`-72.0 ms`** | `1.21× → 1.50×` | `629.3 → 762.7` |
| `4` | `431.5 ms` | **`348.2 ms`** | **`1.239×`** | **`-83.3 ms`** | `1.42× → 1.90×` | `634.0 → 764.3` |
| `8` | `409.7 ms` | **`345.8 ms`** | **`1.185×`** | **`-64.0 ms`** | `1.60× → 1.96×` | `644.0 → 733.8` |
| `12` | `406.6 ms` | **`336.6 ms`** | **`1.208×`** | **`-70.0 ms`** | `1.87× → 2.08×` | `696.5 → 772.3` |
| `16` | `401.4 ms` | **`339.6 ms`** | **`1.182×`** | **`-61.8 ms`** | `2.10× → 2.12×` | `700.1 → 753.1` |
| **`auto`** | `442.5 ms` | **`372.5 ms`** | **`1.188×`** | **`-70.0 ms`** | `1.62× → 2.09×` | `645.7 → 749.4` |

### 2. Native `--target wasm-direct --wasm-memory64 -O2` (`native.json`, frozen `selfhost`, 100% bit-identical Wasm64)

| `--jobs` | `origin/main` PGO | `perf/higher-concurrency` PGO | Speedup | Wall delta | Peak RSS (MiB) | RSS delta |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1` | `526.0 ms` | `527.6 ms` | `0.997×` | `+1.6 ms` | `461.4 → 461.4` | `0.0 MiB` |
| `2` | `471.3 ms` | **`407.0 ms`** | **`1.158×`** | **`-64.3 ms`** | `580.9 → 632.8` | `+51.9 MiB` |
| `4` | `351.7 ms` | **`342.1 ms`** | **`1.028×`** | `-9.6 ms` | `709.8 → 664.0` | **`-45.8 MiB`** |
| `8` | `354.1 ms` | **`345.4 ms`** | **`1.025×`** | `-8.7 ms` | `679.4 → 629.8` | **`-49.5 MiB`** |
| `12` | `353.5 ms` | **`331.0 ms`** | **`1.068×`** | **`-22.5 ms`** | `713.6 → 668.8` | **`-44.8 MiB`** |
| `16` | `342.4 ms` | **`326.6 ms`** | **`1.048×`** | **`-15.7 ms`** | `696.9 → 651.2` | **`-45.8 MiB`** |
| **`auto`** | `343.8 ms` | **`326.3 ms`** | **`1.054×`** | **`-17.5 ms`** | `679.1 → 647.4` | **`-31.7 MiB`** |

### 3. Native `--check` (`native.json`, frozen `selfhost`)

| `--jobs` | `origin/main` PGO | `perf/higher-concurrency` PGO | Speedup | Wall delta | Peak RSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| `1` | `303.6 ms` | **`298.5 ms`** | `1.017×` | `-5.2 ms` | `325.0 → 325.1` |
| `4` | `307.6 ms` | `308.1 ms` | `0.999×` | `+0.5 ms` | `387.4 → 389.7` |
| `8` | `299.2 ms` | **`298.1 ms`** | `1.004×` | `-1.2 ms` | `354.7 → 351.9` |
| `16` | `286.5 ms` | **`283.2 ms`** | `1.012×` | `-3.3 ms` | `366.2 → 360.1` |
| **`auto`** | `300.2 ms` | **`295.9 ms`** | `1.015×` | `-4.3 ms` | `354.5 → 357.8` |

### 4. Native In-Process AOT (`aot.json`, `aot_recheck.json`)

#### `--target aot-x64 -O2` (frozen `selfhost`)

| `--jobs` | `origin/main` PGO | `perf/higher-concurrency` PGO | Speedup | Wall delta | CPU/wall (B → A) | Peak RSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1` | `3,182.6 ms` | **`3,160.5 ms`** | `1.007×` | `-22.1 ms` | `1.00× → 1.00×` | `871.6 → 871.5` |
| `2` | `1,863.6 ms` | **`1,814.9 ms`** | `1.027×` | `-48.7 ms` | `1.78× → 1.86×` | `1,035.1 → 1,085.5` |
| `4` | `1,361.6 ms` | **`1,171.9 ms`** | **`1.162×`** | **`-189.7 ms`** | `2.73× → 3.34×` | `1,167.0 → 1,136.1` |
| `8` | `848.2 ms` | **`828.6 ms`** | `1.024×` | `-19.6 ms` | `5.17× → 5.51×` | `1,171.4 → 1,178.2` |
| `12` | `766.9 ms` | **`703.2 ms`** | **`1.091×`** | **`-63.7 ms`** | `6.87× → 7.39×` | `1,264.1 → 1,241.3` |
| `16` *(run 1 / recheck)* | `675.3 / 682.4 ms` | `706.2 / 692.7 ms` | `0.956× / 0.985×` | `+30.9 / +10.3 ms` | `7.76× → 7.46×` | **`1,263.6 → 1,222.9`** (`-40.7 MiB`) |
| **`auto`** *(run 1 / recheck)* | `814.9 / 891.6 ms` | **`642.8 / 683.5 ms`** | **`1.268× / 1.304×`** | **`-172.1 / -208.1 ms`** | **`4.99× → 8.31×`** | `1,177.7 → 1,220.6` |

#### `--target aot-aarch64 -O2` (frozen 502-fn 200K-node pure Goose app, 100% bit-identical ELF)

| `--jobs` | `origin/main` PGO | `perf/higher-concurrency` PGO | Speedup | Wall delta | CPU/wall (B → A) | Peak RSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1` | `321.2 ms` | **`314.1 ms`** | `1.023×` | `-7.2 ms` | `1.00× → 1.00×` | `118.6 → 119.1` |
| `2` | `192.8 ms` | **`189.9 ms`** | `1.015×` | `-2.9 ms` | `1.76× → 1.77×` | `130.1 → 134.6` |
| `4` | `121.1 ms` | **`114.6 ms`** | **`1.057×`** | `-6.5 ms` | `2.91× → 3.04×` | `134.1 → 144.5` |
| `8` | `97.3 ms` | **`93.4 ms`** | **`1.042×`** | `-3.9 ms` | `4.56× → 4.70×` | `140.5 → 152.1` |
| `12` | `95.1 ms` | **`92.8 ms`** | `1.025×` | `-2.3 ms` | `5.51× → 5.93×` | `144.6 → 153.0` |
| `16` | `88.3 ms` | **`84.2 ms`** | **`1.049×`** | `-4.2 ms` | `6.00× → 6.44×` | `149.7 → 158.0` |
| **`auto`** | `90.4 ms` | **`85.1 ms`** | **`1.062×`** | `-5.3 ms` | `6.03× → 6.26×` | `145.0 → 156.4` |

### 5. Portable Wasm64 Compiler (`portable.json`, frozen `selfhost`, 100% bit-identical Wasm64, `--threads 16`)

Both `before` and `after` images are built with identical flags (`--pipeline` without `--outline`; `--slim --bundled-host` for slim). Binary sizes shrunk slightly (`10,484,775 → 10,466,241 B` std; `6,417,892 → 6,400,514 B` slim).

| Host / mode | `--jobs` | `origin/main` | `perf/higher-concurrency` | Speedup | Wall delta | `worker_join_ns` (B → A) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Wasmtime AOT cached (`--slim`)** | `3` | `647.0 ms` | **`644.7 ms`** | `1.004×` | `-2.3 ms` | `87.5 → 72.7 ms` | `1,172.0 → 1,169.2` |
| **Wasmtime AOT cached (`--slim`)** | `4` | `634.8 ms` | **`615.1 ms`** | **`1.032×`** | `-19.7 ms` | `71.6 → 47.3 ms` | `1,170.2 → 1,253.7` |
| **Wasmtime AOT cached (`--slim`)** | `6` | `637.3 ms` | **`595.4 ms`** | **`1.070×`** | **`-41.9 ms`** | **`81.8 → 4.9 ms`** | `1,170.1 → 1,462.2` |
| **Wasmtime AOT cached (`--slim`)** | `8` | `635.0 ms` | **`624.7 ms`** | `1.016×` | `-10.3 ms` | — | `1,170.2 → 1,461.5` |
| **Wasmtime AOT cached (`--slim`)** | **`auto`** | `679.2 ms` | **`584.8 ms`** | **`1.161×`** | **`-94.4 ms`** | **`102.4 → 12.5 ms`** | `1,052.2 → 1,462.1` |
| **Wasmtime AOT cached (standard)** | `3` | `776.1 ms` | **`743.8 ms`** | **`1.044×`** | `-32.4 ms` | `91.8 ms` | `1,237.5 → 1,234.6` |
| **Wasmtime AOT cached (standard)** | `6` | `688.6 ms` | **`654.6 ms`** | **`1.052×`** | `-34.0 ms` | **`59.0 → 19.4 ms`** | `1,236.7 → 1,558.7` |
| **Wasmtime AOT cached (standard)** | `8` | `675.0 ms` | **`646.5 ms`** | **`1.044×`** | `-28.4 ms` | — | `1,236.8 → 1,558.3` |
| **Wasmtime AOT cached (standard)** | **`auto`** | `709.3 ms` | **`648.0 ms`** | **`1.095×`** | **`-61.3 ms`** | **`116.3 → 11.5 ms`** | `1,085.7 → 1,559.2` |
| **Wasmtime AOT `--fast` (`--slim`, cold JIT)** | **`auto`** | `1,709.5 ms` | **`1,680.1 ms`** | `1.018×` | `-29.4 ms` | — | `1,416.2 → 1,777.6` |
| **Node V8 `v26.13.1` (`--v8 --slim`)** | `1` | `1,953.0 ms` | **`1,884.4 ms`** | `1.036×` | `-68.6 ms` | — | `687.8 → 689.5` |
| **Node V8 `v26.13.1` (`--v8 --slim`)** | `3` | `1,074.8 ms` | **`1,016.5 ms`** | **`1.057×`** | `-58.2 ms` | — | `1,560.2 → 1,544.8` |
| **Node V8 `v26.13.1` (`--v8 --slim`)** | `4` | `1,037.2 ms` | **`1,006.2 ms`** | `1.031×` | `-31.1 ms` | — | `1,580.0 → 1,680.2` |
| **Node V8 `v26.13.1` (`--v8 --slim`)** | `6` | `1,019.3 ms` | **`966.6 ms`** | **`1.054×`** | `-52.7 ms` | — | `1,577.6 → 1,945.5` |
| **Node V8 `v26.13.1` (`--v8 --slim`)** | `8` | `1,022.7 ms` | **`974.4 ms`** | **`1.050×`** | `-48.2 ms` | — | `1,589.6 → 1,941.2` |
| **Node V8 `v26.13.1` (`--v8 --slim`)** | **`auto`** | `875.9 ms` | **`873.4 ms`** | `1.003×` | `-2.5 ms` | — | `1,370.1 → 1,379.2` |

### 6. Generated-Program Runtime (`runtime.json`, all 10 `examples/*.goose`)

All 10 examples (`squares`, `tour`, `functions`, `errors`, `sieve`, `sorting`, `sudoku`, `maze`, `vm`, `life`) produce **100% byte-identical** Wasm64 binaries, **100% byte-identical** native `-O2` C outputs, exact `expected/*.out` stdout digests, and zero runtime regression.

## Preserved Rejected Experiments

1. **Disjoint-slab parallel concrete body typechecking (`check_parallel_bodies`, v1–v7, reverted):**
   - Achieved 100% bit-exact Wasm64 equivalence with `origin/main` across `--jobs 1 == 4 == 8` via token-range Phase 0, specialization-safe Phase 1A gating, two-pass builtin-first merge, local-slotted per-worker `Checker` tables (~60 KB/worker), and exact DFS replay.
   - **Why rejected:** On 80 KLOC `selfhost`, serial `check_function` already finishes in ~85 ms; snapshot/undo, post-walk, rebase, and 437 specialization/operator bailouts added ~2.9× CPU work, yielding `109–117 ms` at `W = 7` vs `100–107 ms` serial (`0.92–0.98×`) for ~900 LOC of complexity.
2. **Persistent SPMD `life_par_validate` inside `gp_life_val_spmd_dispatch` (tested in `e81f7dd`, reverted in `e454481`):**
   - Disabled on `selfhost` under `separate_shrinks` (where warm serial validation remained faster) and violated plain upstream Goose `v2026.6 check` (`§5.1`, shrinking `watch_next_ident` / `build_slots` while `spmd` held references into `l`).
   - **Resolution:** Restored per-wave `life_par_validate` while retaining `e81f7dd`'s verified parallel `LifeBodyCol` prep fusion and `wn >= 128` threshold.
3. **Unconditional `--jobs auto` multi-worker fan-out on `--v8` builds (measured before `dee4432`, refined in `dee4432`):**
   - Spawning 4 extra Node/V8 `worker_threads` isolates under `--jobs auto` regressed single-shot Node V8 wall time (`947.2 → 1,086.1 ms`, `0.872×`) and RSS (`+558.6 MiB`). Keeping `--jobs auto` on `Emit-0` for `--v8` builds eliminated the regression (`875.9 → 873.4 ms`, `1.003×`) while preserving `1.031×–1.057×` wins at explicit `--jobs 3..8` and `1.095× / 1.161×` wins on Wasmtime AOT `--jobs auto`.

## Qualification Summary

Full qualification logs and reports are archived in [`qualification.json`](qualification.json) and [`checks.json`](checks.json):

- **3-stage bootstrap fixed point (`scripts/bootstrap.py --verify`):** `fixed_point: true` (`gen2 == gen3` C SHA-256 `df81ddd8e72dce95...`).
- **Plain upstream Goose `v2026.6 check`:** `goose check selfhost/main.goose --stdlib stdlib` exited `0` (`0` errors).
- **Conformance (`scripts/qualify.py`):**
  - Native + Wasm32: **`11,717 / 11,719`** passed (`2` known gaps, `0` unexpected).
  - Native split units (`--native-units 3`): **`6,940 / 6,940`** passed (`0` failures).
  - Direct Wasm64 (`--wasm-memory64`): **`4,773 / 4,779`** passed (`6` known gaps, `0` unexpected).
- **Native runtime checks (`native/tests/check.py`):** **`54 steps ok`**.
- **Output equivalence vs `origin/main`:** **`10,718 / 10,721`** byte-identical (`100%` of Wasm32 & Wasm64 outputs; only 3 expected C diffs: `selfhost/main.goose` `native0`/`native2` from embedded `compiler_parallel.h`/`compiler_wtime_aot.h`, and 1 zero-init line in `tests/fixtures/contracts/root-struct/storage.goose` `native2` from provenance-invariant `cc_local_initialized`).
- **Unit, Rust, & portable checks:** All 26 `scripts/qualify.py` unit test modules passed, plus `122/122` extra Python unit tests (`6` skipped), `host/wtime-aot-ffi` (`0` failed), `host/rust` (`10/10` passed), standalone `wasm-direct` (`0` thread/queue imports, `--version` OK), and `selfhost/wasm-jobs/check.py --pipeline` (all 14 cases + AOT & V8 self-build fixed point).
