# Direct Wasm Multi-Instance Threading Benchmark vs Upstream Goose `v2026.5` (`2026-12-08`)

Pinned evaluation of unmodified upstream Goose concurrency (`thread_fn`, `hardware_threads()`, `thread_spawn`, `thread_wait`, `qput`, `qget`) compiled directly to **Wasm32** and **Wasm64** without Wasm Threads or `SharedArrayBuffer` linear memory, benchmarked against **upstream Goose `v2026.5` (`goose build --cc clang -O2`)** as the primary baseline (with `goosew --target c -O2` Native C alongside it).

Each Wasm worker executes in its own private Wasm instance and linear memory, so spawning threads never shrinks per-thread stack or region partitions. The host decides concurrency at run time (`--threads N` / `GOOSE_THREADS` on Wasm hosts; `taskset` CPU affinity on Native C / upstream Goose) on the **exact same compiled binary**.

![Multithreaded Wasm speedup (1 to 16 threads)](wasm_threads_speedup.svg)

![8-core wall time: Mandelbrot 1536x1536](wasm_threads_walltime.svg)

## Pinned Environment, Sources & Tools

| Item | Identity |
|---|---|
| Host | `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (AMD Ryzen 7 7800X3D, 8C/16T: CPUs `0–7` physical, `8–15` SMT) |
| **Upstream baseline** | `goose v2026.5 (runtime e5a0f153665a)` (`build/upstream-v2026.5/goose-v2026.5-linux-x64/goose`, SHA-256 `5b70aa8b6304ce46...`, `--cc clang -O2`, warm runtime cache) |
| **Compiler (`goosew`)** | `goose-to-wasm v2026.5-4 (Goose v2026.5)` (`build/bin/goosew`, SHA-256 `5341941dff9bf5d2...`) |
| Native C compiler | `clang version 23.1.5` (`-std=gnu11 -O2 -fno-strict-aliasing -ffp-contract=off -lm -ldl -pthread`) |
| JavaScript runtime | Node `v26.13.1` (`worker_threads` + JSPI `WebAssembly.Suspending`/`WebAssembly.promising`) |
| Rust hosts (SHA-256) | `goose-wtime-aot` `410c3206...` · `goose-wasmtime` `08c3e316...` · `goose-wtime` (`#![forbid(unsafe_code)]`) `9de61c65...` |
| Methodology | 1 warmup + 3 measured end-to-end process wall runs per cell (median reported), 100% stdout checksum identity verified |
| Raw data & scripts | [`results.json`](results.json) · [`js_sab_followup.json`](js_sab_followup.json) · [`measure.py`](measure.py) · [`plot.py`](plot.py) · [`workloads/`](workloads/) |

### Compiled Artifact Sizes & Build Times

| Frozen Workload | Upstream Goose `v2026.5` (warm runtime) | Direct Wasm32 `-O2` (`goosew`) | Direct Wasm64 `-O2` (`goosew`) | `goosew` Native C (cold monolithic Clang) |
|---|---:|---:|---:|---:|
| [`mandelbrot_tiles.goose`](workloads/mandelbrot_tiles.goose) (`113` LOC) | `92,552 B` (`68.98 ms`) | **`4,748 B` (`3.35 ms`)** | **`4,834 B` (`2.86 ms`)** | `47,312 B` (`190.22 ms`: `3.15` emit + `187.07` Clang) |
| [`mandelbrot_wtime.goose`](workloads/mandelbrot_wtime.goose) (`111` LOC) | `92,552 B` (`72.91 ms`) | **`4,742 B` (`3.13 ms`)** | **`4,828 B` (`2.98 ms`)** | `47,312 B` (`195.07 ms`) |
| [`queue_pipeline.goose`](workloads/queue_pipeline.goose) (`67` LOC) | `92,592 B` (`72.41 ms`) | **`8,962 B` (`3.29 ms`)** | **`9,190 B` (`2.88 ms`)** | `55,584 B` (`221.05 ms`) |
| [`memory_isolation_16m.goose`](workloads/memory_isolation_16m.goose) (`39` LOC) | `92,560 B` (`64.76 ms`) | **`4,151 B` (`3.23 ms`)** | **`4,218 B` (`3.02 ms`)** | `47,360 B` (`181.27 ms`) |
| [`memory_isolation_256m.goose`](workloads/memory_isolation_256m.goose) (`37` LOC) | `92,560 B` (`66.97 ms`) | **`4,157 B` (`3.29 ms`)** | **`4,224 B` (`2.87 ms`)** | `47,360 B` (`179.67 ms`) |

---

## 1. Multi-Core Compute Scaling (`mandelbrot_tiles.goose`, `1536×1536`, `64` tiles + `4 MiB`/tile scratch)

Every cell below ran the **exact same compiled binary** for its target (`checksum=283861703 scratch=57664` verified on every run). Native thread counts are selected via Linux CPU affinity (`taskset -c 2`, `2-3`, `2-5`, `0-7`, `0-15`), which Goose's native `gs_hardware_threads()` reads via `sched_getaffinity`.

| Runtime / Target | 1t | 2t | 4t | 8t (8 physical cores) | 16t (8C/16T SMT) |
|---|---:|---:|---:|---:|---:|
| **Upstream Goose `v2026.5` (`clang -O2`)** | **`607.1 ms`** (`1.00×`) | `316.7 ms` (`1.92×`) | `175.8 ms` (`3.45×`) | `91.0 ms` (`6.67×`) | **`53.3 ms`** (**`11.38×`**) |
| **`goosew` Native C (`clang -O2`)** | `631.0 ms` (`1.00×`) | `318.2 ms` (`1.98×`) | `167.1 ms` (`3.78×`) | `89.2 ms` (`7.07×`) | `56.6 ms` (`11.16×`) |
| **Direct Wasm32 / `goose-wtime-aot`** | `625.7 ms` (`1.00×`) | `313.3 ms` (`2.00×`) | **`160.9 ms`** (`3.89×`) | **`87.9 ms`** (**`7.11×`**) | `63.7 ms` (`9.82×`) |
| **Direct Wasm64 / `goose-wtime-aot`** | `619.1 ms` (`1.00×`) | **`312.4 ms`** (`1.98×`) | `162.2 ms` (`3.82×`) | `90.5 ms` (`6.84×`) | `67.2 ms` (`9.22×`) |
| **Direct Wasm32 / `goose-wasmtime`** | `661.2 ms` (`1.00×`) | `335.9 ms` (`1.97×`) | `169.9 ms` (`3.89×`) | `97.5 ms` (`6.78×`) | `72.5 ms` (`9.12×`) |
| **Direct Wasm64 / `goose-wasmtime`** | `679.6 ms` (`1.00×`) | `344.9 ms` (`1.97×`) | `180.6 ms` (`3.76×`) | `99.7 ms` (`6.82×`) | `74.3 ms` (`9.14×`) |
| **Direct Wasm32 / Node (`--no-liftoff`)** | `828.0 ms` (`1.00×`) | `436.8 ms` (`1.90×`) | `255.0 ms` (`3.25×`) | `172.2 ms` (`4.81×`) | `147.6 ms` (`5.61×`) |
| **Direct Wasm64 / Node (`--no-liftoff`)** | `807.4 ms` (`1.00×`) | `441.3 ms` (`1.83×`) | `259.3 ms` (`3.11×`) | `170.1 ms` (`4.75×`) | `153.2 ms` (`5.27×`) |
| **Direct Wasm32 / `host/web` Worker (`--no-liftoff`)** | `859.5 ms` (`1.00×`) | `474.2 ms` (`1.81×`) | `297.6 ms` (`2.89×`) | `206.5 ms` (`4.16×`) | `195.7 ms` (`4.39×`) |
| **Direct Wasm32 / Node (default V8 Liftoff+JSPI)**\* | `1,357.8 ms` (`1.00×`) | `1,507.6 ms` (`0.90×`) | `1,541.7 ms` (`0.88×`) | `394.3 ms` (`3.44×`) | `286.4 ms` (`4.74×`) |
| **Direct Wasm32 / `host/web` Worker (default V8)**\* | `1,440.3 ms` (`1.00×`) | `1,803.7 ms` (`0.80×`) | `617.0 ms` (`2.33×`) | `324.9 ms` (`4.43×`) | `344.5 ms` (`4.18×`) |

*\*V8 tiering note: On a `WebAssembly.Module` shared across workers whose main worker loop suspends via JSPI (`qget`), V8's Liftoff baseline compiler stalls dynamic TurboFan tier-up at 2–4 threads until background compilation finishes. Disabling Liftoff (`--no-liftoff`) removes the stall (`828.0 ms → 172.2 ms` at 8t, `147.6 ms` at 16t).*

---

## 2. Safe-Rust `goose-wtime` Interpreter Scaling (`mandelbrot_wtime.goose`, `256×256`, `32` tiles)

Separate lighter workload sized for the pure safe-Rust `#![forbid(unsafe_code)]` interpreter (`checksum=2877777 scratch=21152`), alongside upstream Goose `v2026.5`, `goosew` Native C, and Wasm JIT references on the exact same `256×256` input:

| Runtime / Target | 1t | 2t | 4t | 8t | 16t |
|---|---:|---:|---:|---:|---:|
| **`goose-wtime` Wasm32 (safe-Rust)** | `443.8 ms` (`1.00×`) | `231.5 ms` (`1.92×`) | `121.2 ms` (`3.66×`) | **`73.6 ms`** (**`6.03×`**) | **`67.5 ms`** (**`6.57×`**) |
| **`goose-wtime` Wasm64 (safe-Rust)** | `445.2 ms` (`1.00×`) | `237.9 ms` (`1.87×`) | `119.3 ms` (`3.73×`) | **`83.7 ms`** (`5.32×`) | **`66.4 ms`** (**`6.70×`**) |
| `goose-wtime-aot` Wasm32 (reference) | `10.4 ms` (`1.00×`) | `6.8 ms` (`1.53×`) | `4.8 ms` (`2.19×`) | `4.3 ms` (`2.42×`) | `5.4 ms` (`1.92×`) |
| `goose-wasmtime` Wasm32 (reference) | `12.2 ms` (`1.00×`) | `8.2 ms` (`1.49×`) | `6.4 ms` (`1.92×`) | `5.8 ms` (`2.10×`) | `6.1 ms` (`2.01×`) |
| `goosew` Native C (`clang -O2`, reference) | `7.5 ms` (`1.00×`) | `4.5 ms` (`1.66×`) | `2.9 ms` (`2.60×`) | `2.6 ms` (`2.87×`) | `2.6 ms` (`2.84×`) |
| Upstream Goose `v2026.5` (reference) | `7.1 ms` (`1.00×`) | `4.4 ms` (`1.62×`) | `2.9 ms` (`2.46×`) | `2.6 ms` (`2.75×`) | `1.8 ms` (`3.85×`) |

---

## 3. Typed-Queue Structured Packet Pipeline (`queue_pipeline.goose`, `5,000 × ~1 KiB` round-trips = `10,000` transfers)

Measures cross-instance serialization (`struct Packet { id, seq, payload: i64[>..] }` → `Reply`) + host queue IPC vs shared-process Native C queues (`packets=5000 total=364429820`):

| Runtime / Target | 1t | 2t | 4t | 8t | Peak Throughput (4t) |
|---|---:|---:|---:|---:|---:|
| **Upstream Goose `v2026.5` (`clang -O2`)** | `5.4 ms` | `4.5 ms` | **`4.0 ms`** (`1.34×`) | `5.9 ms` | `2,469k pkt/s` (`~2.5 GB/s`) |
| **`goosew` Native C (`clang -O2`)** | `6.8 ms` | `5.7 ms` | **`4.9 ms`** (`1.40×`) | `6.1 ms` | `2,044k pkt/s` (`~2.0 GB/s`) |
| **Direct Wasm64 / `goose-wtime-aot`** | `26.0 ms` | `15.8 ms` | **`11.8 ms`** (`2.20×`) | `13.9 ms` | **`848k pkt/s`** (`~848 MB/s`) |
| **Direct Wasm32 / `goose-wtime-aot`** | `26.5 ms` | `14.9 ms` | **`13.0 ms`** (`2.04×`) | `14.5 ms` | **`770k pkt/s`** (`~770 MB/s`) |
| **Direct Wasm32 / `goose-wasmtime`** | `30.6 ms` | `17.6 ms` | **`13.3 ms`** (`2.30×`) | `13.5 ms` | **`751k pkt/s`** (`~751 MB/s`) |
| **Direct Wasm64 / `goose-wasmtime`** | `31.7 ms` | `19.9 ms` | `16.7 ms` (`1.90×`) | `14.1 ms` | `598k pkt/s` (`710k` at 8t) |
| **Direct Wasm32 / Node (`--no-liftoff`)** | `208.4 ms` | `137.9 ms` | **`123.0 ms`** (`1.69×`) | `133.3 ms` | `81k pkt/s` (`postMessage` + JSPI) |
| **Direct Wasm32 / `host/web` (`--no-liftoff`)** | `235.0 ms` | `177.1 ms` | `171.2 ms` (`1.37×`) | **`169.8 ms`** | `59k pkt/s` (Web Worker + JSPI) |
| **Direct Wasm32 / `goose-wtime` (safe-Rust)** | `1,647.1 ms` | `835.4 ms` | `418.6 ms` (`3.94×`) | **`247.7 ms`** (`6.65×`) | `40k pkt/s` (8t) |

#### Separate follow-up reference run: JS `SharedArrayBuffer` queue transport & zero-copy transferables (`2026-12-08`)

Re-measuring the **exact same frozen [`queue_pipeline.goose`](workloads/queue_pipeline.goose)** (compiled with `build/bin/goosew` v2026.6, `-O2`, 1 warmup + 3 measured end-to-end process runs, `packets=5000 total=364429820`, Node `v26.13.1`, same Ryzen 7 7800X3D host) after upgrading `host/web/threads.js`, `host/web/thread_worker.js`, `host/web/index.js`, and `scripts/run_wasm.mjs` with automatic `SharedArrayBuffer` queue transport (`Atomics.wait` on workers, `Atomics.waitAsync` on main, direct Wasm-memory ↔ SAB copy) and bidirectional zero-copy `ArrayBuffer` transfers on the non-SAB fallback path (same `.wasm` binary, zero Wasm ABI changes):

| JS Host / Transport (`queue_pipeline.goose`, `10,000 × 1 KiB`) | 1t | 2t | 4t | 8t | 4t Wall Speedup vs Original |
|---|---:|---:|---:|---:|---:|
| **Node SAB queue (default V8)** | `84.6 ms` | `73.3 ms` | **`70.2 ms`** | `79.3 ms` | **`1.75×`** (vs `123.0 ms` baseline; ~`30 ms` Node boot + worker spawn) |
| **Node SAB queue (`--no-liftoff`)** | `88.5 ms` | `81.0 ms` | **`82.6 ms`** | `93.4 ms` | **`1.49×`** (1t `208.4 → 88.5 ms`, **`2.35×`**) |
| Node transferable fallback (`GOOSE_SHARED_QUEUE=0`, `--no-liftoff`) | `197.9 ms` | `133.9 ms` | `132.7 ms` | `134.0 ms` | Fallback for non-COOP/COEP pages |
| **`host/web` Web Worker SAB (default V8)** | `105.1 ms` | `95.4 ms` | **`92.3 ms`** | `100.7 ms` | **`1.85×`** (vs `171.2 ms` baseline) |
| **`host/web` Web Worker SAB (`--no-liftoff`)** | `128.8 ms` | `122.4 ms` | **`121.5 ms`** | `133.1 ms` | **`1.41×`** (1t `235.0 → 128.8 ms`, **`1.82×`**) |
| `host/web` transferable fallback (`sharedQueue: false`, `--no-liftoff`) | `244.4 ms` | `183.6 ms` | `178.6 ms` | `195.8 ms` | Fallback for non-COOP/COEP pages |

To isolate steady-state IPC from Node + worker startup (~`55 ms`), two additional paired probes on the same host (default Node `v26.13.1`) show:
- **`50,000 × 1 KiB` transfers (`25,000` round-trips, `GOOSE_SHARED_QUEUE_SLOTS=65536`):** Node 4t drops from **`439.8 ms`** (transferable `postMessage`) to **`122.3 ms`** (SAB, **`3.60×`** end-to-end; ~`5.7×` pure IPC, ~`750k pkt/s` / `~750 MB/s` steady state), and 1t drops from **`909.0 ms`** to **`199.6 ms`** (**`4.55×`**).
- **Large buffers (`200 × 256 KiB` round-trips = `100 MiB` moved, 1t):** **`48.3 ms`** (SAB) and **`62.2 ms`** (transferable fallback, zero-copy `ArrayBuffer` transfers in both directions).

![JS Queue Transport: Transferable postMessage vs SharedArrayBuffer](wasm_threads_js_sab.svg)

---

## 4. Barrier-Synchronized Private Memory Isolation (`8` concurrent workers)

All 8 workers allocate and grow a private `i64[>..]` array, then hold it live behind a `Ready`/`Release` queue barrier until all 8 finish — exceeding the single-instance Wasm32 linear memory ceiling by **2×** without shrinking any thread's stack or region partition:

| Scenario (`--threads 8`, Wasm32 `-O2`) | Upstream Goose `v2026.5` | `goosew` Native C | `goose-wtime-aot` | `goose-wasmtime` | Node (`--no-liftoff`) | `host/web` (`--no-liftoff`) | `goose-wtime` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Default `16 MiB`-max Wasm32** (`8 × 4 MiB` peak = **`32 MiB` live**) | `3.5 ms` | `4.4 ms` | **`5.0 ms`** | `7.5 ms` | `75.9 ms` | `112.4 ms` | `133.4 ms` |
| **`256 MiB`-max Wasm32** (`8 × 64 MiB` peak = **`512 MiB` live**) | `14.5 ms` | `17.4 ms` | **`21.2 ms`** | `33.8 ms` | `94.0 ms` | `127.8 ms` | — |

![Safe-Rust wtime interpreter scaling (Mandelbrot 256x256)](wasm_threads_wtime.svg)

![Typed-queue IPC latency (10,000 x 1 KiB transfers at 4t)](wasm_threads_ipc.svg)

## Reproducing

```sh
python3 bench/results/2026-12-08/wasm-threads/measure.py --warmups 1 --samples 3
python3 bench/results/2026-12-08/wasm-threads/plot.py
```
