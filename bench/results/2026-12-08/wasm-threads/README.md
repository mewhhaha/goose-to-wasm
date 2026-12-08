# Direct Wasm Multi-Instance Threading Benchmark (`2026-12-08`)

Pinned evaluation of unmodified upstream Goose concurrency (`thread_fn`, `hardware_threads()`, `thread_spawn`, `thread_wait`, `qput`, `qget`) compiled directly to **Wasm32** and **Wasm64** without Wasm Threads or `SharedArrayBuffer` linear memory, compared against **Native C (`clang -O2 -pthread`)** from the exact same Goose source files.

Each worker executes in its own private Wasm instance and linear memory, so spawning threads never shrinks per-thread stack or region partitions. The host decides concurrency at run time (`--threads N` / `GOOSE_THREADS` on Wasm hosts; `taskset` CPU affinity on Native C) on the **exact same compiled binary**.

![Direct Wasm Multi-Instance Threading Scaling](wasm_threads_scaling.svg)

## Pinned Environment, Sources & Tools

| Item | Identity |
|---|---|
| Host | `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (AMD Ryzen 7 7800X3D, 8C/16T: CPUs `0–7` physical, `8–15` SMT) |
| Load average | Start `[2.17, 2.98, 3.81]` → End `[5.07, 4.14, 4.12]` |
| Git commit | `2fe991e53967503d030c0b4f8eaf8cca84a66b4c` |
| Compiler (`build/bin/goosew`) | `goose-to-wasm v2026.5-4 (Goose v2026.5)`, SHA-256 `5341941dff9bf5d2...` |
| Native C compiler | `clang version 23.1.5` (`-std=gnu11 -O2 -fno-strict-aliasing -ffp-contract=off -lm -ldl -pthread`) |
| JavaScript runtime | Node `v26.13.1` (`worker_threads` + JSPI `WebAssembly.Suspending`/`WebAssembly.promising`) |
| Rust hosts (SHA-256) | `goose-wtime-aot` `410c3206...` · `goose-wasmtime` `08c3e316...` · `goose-wtime` (`#![forbid(unsafe_code)]`) `9de61c65...` |
| Methodology | 1 warmup + 5 measured end-to-end process wall runs per cell (median reported), 100% stdout checksum identity verified |
| Raw data & scripts | [`results.json`](results.json) · [`measure.py`](measure.py) · [`plot.py`](plot.py) · [`workloads/`](workloads/) |

### Compiled Artifact Sizes & Build Times

| Frozen Workload | Wasm32 `-O2` | Wasm64 `-O2` | Native C (`goosew` + Clang `-O2`) |
|---|---:|---:|---:|
| [`mandelbrot_tiles.goose`](workloads/mandelbrot_tiles.goose) (`113` LOC) | `4,748 B` (`3.15 ms`) | `4,834 B` (`3.14 ms`) | `47,312 B` (`190.15 ms`: `2.96` emit + `187.19` Clang) |
| [`mandelbrot_wtime.goose`](workloads/mandelbrot_wtime.goose) (`111` LOC) | `4,742 B` (`3.28 ms`) | `4,828 B` (`3.02 ms`) | `47,312 B` (`186.91 ms`) |
| [`queue_pipeline.goose`](workloads/queue_pipeline.goose) (`67` LOC) | `8,962 B` (`3.54 ms`) | `9,190 B` (`3.03 ms`) | `55,584 B` (`222.85 ms`) |
| [`memory_isolation_16m.goose`](workloads/memory_isolation_16m.goose) (`39` LOC) | `4,151 B` (`3.12 ms`) | `4,218 B` (`2.87 ms`) | `47,360 B` (`178.18 ms`) |
| [`memory_isolation_256m.goose`](workloads/memory_isolation_256m.goose) (`37` LOC) | `4,157 B` (`2.99 ms`) | `4,224 B` (`2.73 ms`) | `47,360 B` (`180.47 ms`) |

---

## 1. Multi-Core Compute Scaling (`mandelbrot_tiles.goose`, `1536×1536`, `64` tiles + `4 MiB`/tile scratch)

Every cell below ran the **exact same compiled binary** for its target (`checksum=283861703 scratch=57664` verified on every run). Native C thread count is selected via Linux CPU affinity (`taskset -c 2`, `2-3`, `2-5`, `0-7`, `0-15`), which `gs_hardware_threads()` reads via `sched_getaffinity`.

| Runtime / Target | 1t | 2t | 4t | 8t (8 physical cores) | 16t (8C/16T SMT) |
|---|---:|---:|---:|---:|---:|
| **Direct Wasm64 / `goose-wtime-aot`** | **`621.8 ms`** (`1.00×`) | **`311.2 ms`** (`2.00×`) | **`160.0 ms`** (`3.89×`) | **`87.7 ms`** (**`7.09×`**) | **`61.9 ms`** (**`10.05×`**) |
| **Native C (`clang -O2 -pthread`)** | `629.4 ms` (`1.00×`) | `319.6 ms` (`1.97×`) | `166.5 ms` (`3.78×`) | `90.3 ms` (`6.97×`) | **`59.4 ms`** (**`10.60×`**) |
| **Direct Wasm32 / `goose-wtime-aot`** | **`620.7 ms`** (`1.00×`) | `312.3 ms` (`1.99×`) | `161.4 ms` (`3.85×`) | `92.0 ms` (`6.75×`) | `66.6 ms` (`9.32×`) |
| **Direct Wasm32 / `goose-wasmtime`** | `656.3 ms` (`1.00×`) | `330.6 ms` (`1.98×`) | `171.2 ms` (`3.83×`) | `94.1 ms` (`6.98×`) | `67.5 ms` (`9.72×`) |
| **Direct Wasm64 / `goose-wasmtime`** | `674.0 ms` (`1.00×`) | `341.7 ms` (`1.97×`) | `174.6 ms` (`3.86×`) | `97.1 ms` (`6.94×`) | `69.3 ms` (`9.73×`) |
| **Direct Wasm32 / Node (`--no-liftoff`)** | `814.6 ms` (`1.00×`) | `431.8 ms` (`1.89×`) | `249.7 ms` (`3.26×`) | `169.6 ms` (`4.80×`) | `147.4 ms` (`5.53×`) |
| **Direct Wasm64 / Node (`--no-liftoff`)** | `805.4 ms` (`1.00×`) | `443.8 ms` (`1.81×`) | `255.1 ms` (`3.16×`) | `170.9 ms` (`4.71×`) | `147.1 ms` (`5.47×`) |
| **Direct Wasm32 / `host/web` Worker (`--no-liftoff`)** | `871.8 ms` (`1.00×`) | `475.0 ms` (`1.84×`) | `287.4 ms` (`3.03×`) | `202.8 ms` (`4.30×`) | `183.2 ms` (`4.76×`) |
| **Direct Wasm32 / Node (default V8 Liftoff+JSPI)**\* | `1,505.7 ms` (`1.00×`) | `1,658.7 ms` (`0.91×`) | `1,519.9 ms` (`0.99×`) | `408.9 ms` (`3.68×`) | `295.9 ms` (`5.09×`) |
| **Direct Wasm32 / `host/web` Worker (default V8)**\* | `1,383.5 ms` (`1.00×`) | `1,926.4 ms` (`0.72×`) | `1,833.2 ms` (`0.75×`) | `387.5 ms` (`3.57×`) | `359.4 ms` (`3.85×`) |

*\*V8 tiering note: On a `WebAssembly.Module` shared across workers whose main worker loop suspends via JSPI (`qget`), V8's Liftoff baseline compiler stalls dynamic TurboFan tier-up at 2–4 threads until background compilation finishes. Disabling Liftoff (`--no-liftoff`) removes the stall completely (`814.6 ms → 169.6 ms` at 8t, `147.4 ms` at 16t).*

---

## 2. Safe-Rust `goose-wtime` Interpreter Scaling (`mandelbrot_wtime.goose`, `256×256`, `32` tiles)

Separate lighter workload sized for the pure safe-Rust `#![forbid(unsafe_code)]` interpreter (`checksum=2877777 scratch=21152`), alongside JIT and Native C references on the exact same `256×256` input:

| Runtime / Target | 1t | 2t | 4t | 8t | 16t |
|---|---:|---:|---:|---:|---:|
| **`goose-wtime` Wasm32 (safe-Rust)** | `444.1 ms` (`1.00×`) | `229.5 ms` (`1.93×`) | `114.2 ms` (`3.89×`) | **`70.8 ms`** (**`6.27×`**) | **`62.8 ms`** (**`7.07×`**) |
| **`goose-wtime` Wasm64 (safe-Rust)** | `442.7 ms` (`1.00×`) | `226.2 ms` (`1.96×`) | `121.9 ms` (`3.63×`) | **`69.3 ms`** (**`6.39×`**) | **`63.5 ms`** (**`6.98×`**) |
| `goose-wtime-aot` Wasm32 (reference) | `10.3 ms` (`1.00×`) | `7.0 ms` (`1.47×`) | `5.0 ms` (`2.07×`) | `4.2 ms` (`2.46×`) | `4.5 ms` (`2.26×`) |
| `goose-wasmtime` Wasm32 (reference) | `12.5 ms` (`1.00×`) | `8.3 ms` (`1.50×`) | `6.4 ms` (`1.96×`) | `5.8 ms` (`2.14×`) | `6.3 ms` (`1.97×`) |
| Native C (`clang -O2`, reference) | `7.5 ms` (`1.00×`) | `4.6 ms` (`1.64×`) | `2.8 ms` (`2.68×`) | `2.3 ms` (`3.31×`) | `2.4 ms` (`3.09×`) |

---

## 3. Typed-Queue Structured Packet Pipeline (`queue_pipeline.goose`, `5,000 × ~1 KiB` round-trips = `10,000` transfers)

Measures cross-instance serialization (`struct Packet { id, seq, payload: i64[>..] }` → `Reply`) + host queue IPC vs shared-process Native C queues (`packets=5000 total=364429820`):

| Runtime / Target | 1t | 2t | 4t | 8t | Peak Throughput (4t) |
|---|---:|---:|---:|---:|---:|
| **Native C (`clang -O2 -pthread`)** | `6.9 ms` | `6.1 ms` | **`4.5 ms`** (`1.53×`) | `6.6 ms` | `2,201k pkt/s` (`~2.2 GB/s`) |
| **Direct Wasm64 / `goose-wtime-aot`** | `26.3 ms` | `15.9 ms` | **`12.1 ms`** (`2.17×`) | `14.7 ms` | **`826k pkt/s`** (`~826 MB/s`) |
| **Direct Wasm32 / `goose-wtime-aot`** | `25.4 ms` | `15.4 ms` | **`12.2 ms`** (`2.08×`) | `13.7 ms` | **`820k pkt/s`** (`~820 MB/s`) |
| **Direct Wasm32 / `goose-wasmtime`** | `32.2 ms` | `18.6 ms` | **`13.3 ms`** (`2.42×`) | `13.7 ms` | **`753k pkt/s`** (`~753 MB/s`) |
| **Direct Wasm64 / `goose-wasmtime`** | `32.1 ms` | `19.1 ms` | `15.8 ms` (`2.03×`) | `15.3 ms` | `633k pkt/s` |
| **Direct Wasm32 / Node (`--no-liftoff`)** | `197.2 ms` | `131.6 ms` | **`123.1 ms`** (`1.60×`) | `129.2 ms` | `81k pkt/s` (`postMessage` + JSPI) |
| **Direct Wasm32 / `host/web` (`--no-liftoff`)** | `238.5 ms` | `174.8 ms` | **`164.8 ms`** (`1.45×`) | `172.0 ms` | `61k pkt/s` (Web Worker + JSPI) |
| **Direct Wasm32 / `goose-wtime` (safe-Rust)** | `1,536.1 ms` | `800.0 ms` | `411.2 ms` (`3.74×`) | **`255.8 ms`** (`6.01×`) | `39k pkt/s` (8t) |

---

## 4. Barrier-Synchronized Private Memory Isolation (`8` concurrent workers)

All 8 workers allocate and grow a private `i64[>..]` array, then hold it live behind a `Ready`/`Release` queue barrier until all 8 finish — exceeding the single-instance linear memory ceiling by **2×** without shrinking any thread's stack or region partition:

| Scenario (`--threads 8`, Wasm32 `-O2`) | Native C | `goose-wtime-aot` | `goose-wasmtime` | Node (`--no-liftoff`) | `host/web` (`--no-liftoff`) | `goose-wtime` |
|---|---:|---:|---:|---:|---:|---:|
| **Default `16 MiB`-max Wasm32** (`8 × 4 MiB` peak = **`32 MiB` live**) | `4.0 ms` | **`5.1 ms`** | `7.4 ms` | `79.0 ms` | `115.2 ms` | `142.7 ms` |
| **`256 MiB`-max Wasm32** (`8 × 64 MiB` peak = **`512 MiB` live**) | `43.7 ms` | **`48.2 ms`** | `58.1 ms` | `125.5 ms` | `161.3 ms` | — |

![Direct Wasm Multithreading Deep Dive](wasm_threads_details.svg)

## Reproducing

```sh
python3 bench/results/2026-12-08/wasm-threads/measure.py --warmups 1 --samples 5
python3 bench/results/2026-12-08/wasm-threads/plot.py
```
