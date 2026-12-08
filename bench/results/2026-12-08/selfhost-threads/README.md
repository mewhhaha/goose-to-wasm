# Self-Hosting Multithreaded Compiler Benchmark (`2026-12-08`)

Head-to-head comparison of the **78,112-line self-hosting `goosew` compiler (`selfhost/`) compiling itself** (`selfhost/main.goose` -> Direct Wasm64 `-O2`, 48 files, 9,177,991 bytes emitted) using **pure unmodified Goose `thread_fn`** across **Direct Wasm (`goose-wtime-aot` x64 & `goose-wasmtime`)** vs **Upstream Goose `v2026.5` (Clang `-O2` native)** and **`goosew` Native C (Clang `-O2`)**.

Every single emitted `.wasm` file across all 5 engines, all thread counts (`1, 2, 4, 8`), and all 8 concurrent job slots matched the exact canonical SHA-256 (`9e330eb1d3fceb88b6da5006fe7f4fc3d035d744eac1f0947b8043cf545d1005`).

## 1. Multithreaded Self-Hosting Throughput (`8× selfhost/main.goose`)

Workload: [selfhost_mt.goose](src/selfhost_mt.goose) — compiles **8 full copies of `selfhost/main.goose`** (**625k total LOC**, **73.4 MB** total Wasm64 `-O2` emitted) inside a single process using standard `thread_fn`, `thread_spawn`, `thread_wait`, `qput`, and `qget`.

![8x Self-Compile at 8 Threads — Wall Time](selfhost_mt_walltime.svg)

![8x Self-Compile Speedup (1 to 8 Threads)](selfhost_mt_scaling.svg)

*AMD Ryzen 7 7800X3D (8 cores / 16 threads), Linux x86-64, Clang 23.1.5, Upstream Goose `v2026.5 (runtime e5a0f153665a)`, cached AOT artifacts for Wasm hosts, 3-round medians ([results.json](results.json)).*

| Engine | Compiler build time | 1T | 2T | 4T | **8T wall** | **8T speedup** | **vs Upstream `v2026.5`** | **8T throughput** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`goosew` Native C (Clang `-O2`)** | ~65 s | 5.59 s | 3.07 s | 1.80 s | **1.35 s** | 4.14× | **0.66×** (`1.52×` faster) | **5.92 compiles/s** |
| **Upstream Goose `v2026.5` (Clang `-O2`)** | **37m 53s** | 9.60 s | 5.03 s | 2.83 s | **2.05 s** | 4.69× | **1.00× baseline** | **3.91 compiles/s** |
| **Direct Wasm32 (`goose-wasmtime`)** | ~1.5 s | 11.11 s | 6.09 s | 3.42 s | **2.30 s** | **4.84×** | **1.12×** | **3.49 compiles/s** |
| **Direct Wasm32 (`goose-wtime-aot` x64)** | ~1.5 s | 11.18 s | 5.95 s | 3.39 s | **2.34 s** | **4.79×** (`4.98×` in-proc) | **1.14×** | **3.43 compiles/s** |
| **Direct Wasm64 (`goose-wtime-aot` x64)** | ~1.5 s | 12.06 s | 6.53 s | 3.64 s | **2.53 s** | **4.77×** | **1.24×** | **3.16 compiles/s** |

Key takeaways:
- **`goose-wtime-aot` x64 (Wasm32, zero Clang/LLVM/Wasmtime)** compiles 625k LOC of Goose into 73.4 MB of verified Wasm64 in **2.34 s** — within **14% (`1.14×`)** of upstream Goose `v2026.5` native Clang `-O2` (**2.05 s**), while compiling the compiler binary itself in **~1.5 s** (vs **3m 37s** upstream on unmodified `selfhost/main.goose`, and **37m 53s** on `selfhost_mt.goose`).
- **Multi-instance Wasm scales slightly better than upstream native** (`4.79×`–`4.84×` vs `4.69×`) because each worker runs in an isolated linear memory with zero shared-allocator contention.
- **Note on the `37m 53s` upstream build time:** Plain Goose forbids `thread_fn` from reaching a `root struct` global, so building `selfhost_mt.goose` flattens `selfhost/checker.goose`'s `var wchk_rec` (`WatchChkRecScratch`, 42 growable arrays) into 42 top-level global growable arrays. Under `gdb`, upstream Goose `v2026.5` spends the extra ~34 minutes inside `goose::TypeCheck::GrowOnlyShrinkAt → NoteLiveViews → ShrinkScanVars → UsedAfter → MentionsName` (quadratic AST re-walking across `.clear()`/`.resize()` shrink sites on those 42 globals). Re-testing with upstream `goose v2026.6 (runtime 7dae532b125a)` confirmed the exact same `NoteLiveViews → UsedAfter → MentionsName` stall is still present (`177.4 s` for `goose check` on unmodified `selfhost/main.goose`, >90 s stuck in `MentionsName` on `selfhost_mt.goose`). `goosew` compiles the exact same flattened source in `~1.5 s` (`wtime-aot` x64) / `~65 s` (Native C + Clang `-O2`).

## 2. Single Self-Compile (`selfhost/main.goose`, 78k LOC -> Wasm64 `-O2`)

![Single Self-Compile Wall Time](selfhost_single_compile.svg)

| Engine | Wall (median) | `parse` | `typecheck` (`lifetime`) | `optimize` | `backend` | vs Upstream `v2026.5` |
|---|---:|---:|---:|---:|---:|---:|
| **`goosew` Native C (`--jobs 8`, shared-mem pthreads)** | **670 ms** | 53 ms | 420 ms (`288 ms`) | 95 ms | 59 ms | **0.48×** (`2.09×` faster) |
| **`goosew` Native C (1T)** | **948 ms** | 77 ms | 538 ms (`391 ms`) | 116 ms | 184 ms | **0.68×** (`1.48×` faster) |
| **Upstream Goose `v2026.5` (Clang `-O2`, 1T)** | **1,403 ms** | 52 ms | 1,049 ms (`704 ms`) | 107 ms | 162 ms | **1.00× baseline** |
| **Direct Wasm32 (`goose-wtime-aot` x64, 1T)** | **1,579 ms** | 81 ms | **918 ms** (`682 ms`) | 138 ms | 373 ms | **1.13×** |
| **Direct Wasm32 (`goose-wasmtime`, 1T)** | **1,629 ms** | 95 ms | **938 ms** (`696 ms`) | 163 ms | 380 ms | **1.16×** |
| **Direct Wasm64 (`goose-wtime-aot` x64, 1T)** | **1,878 ms** | 84 ms | **926 ms** (`690 ms`) | 178 ms | 612 ms | **1.34×** |

Notice that on single-threaded self-compilation, `goose-wtime-aot` x64 (Wasm32) already beats `goose-wasmtime` (`1,579 ms` vs `1,629 ms`) and runs `typecheck` faster than upstream Goose `v2026.5` native Clang `-O2` (`918 ms` vs `1,049 ms`).

## 3. Preserved Rejected Experiment: Intra-AST `thread_fn` Parallel Parse inside `selfhost/sources.goose`

Before building the concurrent multi-compilation driver above, we prototyped and verified a pure-Goose `thread_fn` parallel lex+parse wave (`source_parse_wave_threads`) directly inside `selfhost/sources.goose` for single-program compilation, hoping to parallelize single-file self-compilation in both Direct Wasm and upstream Goose `v2026.5`.

It produced **100% SHA-256 bit-exact output** across all thread counts (`1, 2, 4, 8`) in both upstream Goose `v2026.5` and `goose-wtime-aot` x64, but was **measurably slower than serial parsing on both engines**:

| Engine | `--jobs 1` (`parse_ns`) | `--jobs 2` | `--jobs 4` | `--jobs 8` | Verdict |
|---|---:|---:|---:|---:|---|
| **Upstream Goose `v2026.5` (Clang `-O2`)** | **38.1 ms** | 63.1 ms (`1.66×` slower) | 57.1 ms (`1.50×` slower) | 81.2 ms (`2.13×` slower) | Rejected |
| **Direct Wasm32 (`goose-wtime-aot` x64)** | **56.9 ms** | 151.3 ms (`2.66×` slower) | 148.5 ms (`2.61×` slower) | 146.6 ms (`2.58×` slower) | Rejected |
| **Direct Wasm64 (`goose-wtime-aot` x64)** | **57.1 ms** | 163.2 ms (`2.86×` slower) | 162.6 ms (`2.85×` slower) | 156.5 ms (`2.74×` slower) | Rejected |

**Root cause:**
1. Parsing `selfhost/main.goose` produces **80.7 MiB** of AST + token slabs (`43.1 MiB` `Node`s + `33.1 MiB` `Token`s + `4.5 MiB` text) in only `38–57 ms`, and a single `1.25 MB` file (`selfhost/checker_lifetimes.goose`, 27% of all source bytes) caps even zero-copy C `pthreads` to `39 -> 32 ms`.
2. Because plain Goose `thread_fn` enforces isolated per-worker memory and copy-only typed queues (`qput`/`qget`), packing + copying + unpacking 80.7 MiB across worker memories costs more than the entire serial parse. The remaining single-AST passes (`typecheck/lifetime`, `optimize`, `backend`) read an even larger **139 MiB** shared `Program` graph, which is why single-program `--jobs` in `goosew --target c` uses zero-copy shared-memory `native/compiler_parallel.h` (`948 ms -> 670 ms`).
3. **Side-effect discovery:** Adding any frame-owner struct (`struct S { ..., tail: u8[>..] }`) to `selfhost/` flipped `m.prefix_helper >= 0` and `m.ordinary_owners = false` globally across all 2,859 functions in `selfhost/codegen.goose`, growing `goosew32.wasm` from `8.5 MB -> 12.0 MB` and slowing single-threaded execution `7.3×` (`1.3 s -> 9.6 s`); switching the queue payload to plain `u8[>..]` / `i8[>..]` eliminated that cliff completely (`8.6 MB`, `1.34 s`).

### Fixes kept from stress-testing 78k-LOC threaded Wasm
1. **`host/rust/src/run.rs`:** `GOOSE_REGION_PROFILE` and `GOOSE_REGION_STATS` now merge element-wise maximum region high-water marks across the main instance and all spawned worker instances, allowing profiled Wasm32/Wasm64 threaded builds to size worker-only regions automatically.
2. **`selfhost/codegen.goose` (`cg_layout_regions`):** Threaded modules (`m.has_threads`) reserve a `1/16` share of linear memory for the activation/scratch stack so large `qput`/`qget`/`thread_spawn` packets do not exhaust the stack when a module has hundreds of data regions (zero change to non-threaded modules).
3. **`native/compiler_parallel.h`:** `g_cpool_worker_entry` now inherits `gs_gl` from the main thread so C-backend binaries combining `compiler_parallel.h` with `thread_fn` do not segfault at `--jobs > 1`.

## Reproduction

```bash
# Requires build/bin/goosew, host/wtime-aot, host/rust, and upstream Goose v2026.5.
.venv/bin/python bench/results/2026-12-08/selfhost-threads/run.py 3
.venv/bin/python bench/results/2026-12-08/selfhost-threads/charts.py
```
