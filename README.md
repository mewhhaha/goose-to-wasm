# Goose to Wasm

**A fast, self-hosted [Goose](https://github.com/aardappel/goose) compiler built for instant edit-compile-run development.**

Write normal Goose code, compile directly to **WebAssembly in milliseconds** (no C compiler in your dev loop), and build the exact same code into **native binaries or C libraries** when you ship.

**[Download `v2026.6-2`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-2)** · **[Try 9 Goose examples in your browser](https://mewhhaha.github.io/goose-to-wasm/)** · **[CLI Guide](docs/GUIDE.md)** · **[Compatibility Tracker](docs/FEATURES.md)**

![Self-compiling the 75k-LOC compiler (-O2)](bench/results/2026-12-08/compile-speed-campaign/readme_overview.svg)

*The [Dec 8 native toolchain comparison](bench/results/2026-12-08/compile-speed-campaign/README.md) measures time to **produce** Wasm64, a wtime-aot executable or a Clang binary from the same 75.2k lines. To see the compiler itself **running inside wtime-aot**, see [full self-compilation](#large-codebases--incremental-rebuilds) below.*

## Highlights (How to Use It)

Plain upstream [Goose](https://github.com/aardappel/goose) (`v2026.6`, incl. `coro fn` stackless coroutines, `linear` handles, `trusted fn`, `const assert`) — no dialect fork, same code everywhere:

- **Compile & run via Direct Wasm (`3–11 ms`, no C compiler):**
  ```sh
  goosew examples/squares.goose -O2 -o squares.wasm --run
  ```
- **Sub-10 ms incremental rebuilds (`--watch` or `--daemon`):**
  ```sh
  goosew main.goose --watch -O0 -o build/main.wasm     # auto-rebuild on save
  goosew main.goose --daemon -O0 -o build/main.wasm    # fast one-shot CLI builds
  ```
- **Compile for the browser ([`stdlib-web`](stdlib-web/README.md) + [`host/web`](host/web/README.md): WebGL2, Web Audio, Web Workers):**
  ```sh
  goosew app.goose --stdlib stdlib-web -O2 -o app.wasm
  # then in JS: import { runGoose } from "./host/web/index.js"; await runGoose("./app.wasm");
  ```
- **Build a standalone native binary without Clang (`7–32 ms` via `wtime-aot`):**
  ```sh
  goosew examples/squares.goose --target aot-x64 -O2 -o squares --run   # or --target aot-aarch64
  ```
- **Compile to native C / Clang (or emit a C library + header):**
  ```sh
  goosew examples/squares.goose --target c -O2 --run
  goosew app.goose --header app.h -O2 -o app.c                          # embed in C / C++ / Rust
  ```
- **Run multithreaded Wasm (host chooses thread count, private worker memories):**
  ```sh
  goosew jobs.goose -O2 -o jobs.wasm
  host/rust/target/release/goose-wasmtime --threads 4 jobs.wasm         # also wtime-aot, wtime, Node, browser
  ```
- **Fast type & lifetime check + built-in cheatsheet:**
  ```sh
  goosew --check examples/sorting.goose
  goosew guide --cheatsheet
  ```

See [docs/GUIDE.md](docs/GUIDE.md) for `--runner`, `--wasm-memory64`, `--c-split-dir`, `--cache-dir`, and sidecar `.build` files.

---

## Install

**Option A — Prebuilt release (easiest):** download an archive from [Releases](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-2) (`linux-x64`, `macos-arm64`, `macos-x64`, or `windows-x64`; each includes `goosew`, `stdlib`, `stdlib-web`, and `host/web`):

```sh
# Linux / macOS
tar -xzf goose-to-wasm-v2026.6-2-linux-x64.tar.gz
export PATH="$PWD/goose-to-wasm-v2026.6-2-linux-x64/bin:$PATH"
goosew --version
```

```powershell
# Windows (PowerShell)
Expand-Archive goose-to-wasm-v2026.6-2-windows-x64.zip -DestinationPath .
$env:PATH = "$PWD\goose-to-wasm-v2026.6-2-windows-x64\bin;$env:PATH"
goosew --version
```

**Option B — Build from source** (requires Python 3 and `clang` or `gcc`):

```sh
python3 scripts/bootstrap.py --verify
export PATH="$PWD/build/bin:$PATH"
```

---

## Using Multithreaded Wasm

Write normal Goose concurrency (`thread_fn`, `hardware_threads()`, `thread_spawn`, `qput`, `qget`, `thread_wait`) and compile **once** — no Wasm Threads flag, plugins, or mandatory browser COOP/COEP headers required:

```goose
// jobs.goose — plain upstream Goose
struct Job { n: i64 }
struct Answer { sq: i64 }

thread_fn worker() {
    while true {
        let job = qget<Job>();
        if job.n < 0 { return; }
        qput(Answer { sq: job.n * job.n });
    }
}

fn main() {
    let n = hardware_threads();
    var handles: i64[>..] = [];
    for _ in 0..n { handles.push(thread_spawn(worker)); }
    for i in 1..101 { qput(Job { n: i }); }
    for _ in 0..n { qput(Job { n: -1 }); }

    var sum: i64 = 0;
    for _ in 1..101 { sum += qget<Answer>().sq; }
    for h in handles { thread_wait(h); }
    print("threads=", n, " sum=", sum);
}
```

Compile once, then let any host decide how many threads to give it (`--threads N` or `GOOSE_THREADS`):

```sh
goosew jobs.goose -O2 -o jobs.wasm

host/rust/target/release/goose-wasmtime --threads 1 jobs.wasm    # threads=1 sum=338350
host/rust/target/release/goose-wasmtime --threads 4 jobs.wasm    # threads=4 sum=338350
host/wtime-aot/target/release/goose-wtime-aot --threads 4 jobs.wasm
host/wtime/target/release/goose-wtime --threads 4 jobs.wasm
node scripts/run_wasm.mjs --threads 4 jobs.wasm
```

In a browser (uses real Web Workers + WebAssembly JSPI; automatically uses a `SharedArrayBuffer` queue fast path on COOP/COEP pages and falls back to zero-copy `ArrayBuffer` transferables otherwise):

```js
import { runGoose } from "./host/web/index.js";

const bytes = await fetch("./jobs.wasm").then((r) => r.arrayBuffer());
const res = await runGoose(bytes, { threads: 4 });
console.log(res.stdout); // threads=4 sum=338350
```

---

## Calling Host JS / C Functions (`extern fn`)

Goose `extern fn` declarations compile to standard WebAssembly `"env"` imports, so you can call into JavaScript or C host functions directly:

```goose
extern fn host_add(a: i64, b: i64) -> i64;
export fn compute(x: i64) -> i64 { return host_add(x, 7) * 3; }
fn main() {}
```

```js
const noop = () => {};
const { instance } = await WebAssembly.instantiate(wasmBytes, {
  goose: new Proxy({}, { get: () => noop }),
  env: { host_add: (a, b) => a + b },
});
console.log(instance.exports.compute(5n)); // 36n
```

---

## Benchmarks

Charts come from dated runs on an AMD Ryzen 7 7800X3D (8C/16T) Linux host. Each report identifies the reference build and the output checks.

### Everyday dev loop
For independent builds on V8, [`node scripts/run_wasm.mjs goosew.wasm --batch`](docs/TARGET.md#building-several-programs-on-v8) loads the portable compiler once and gives every command a fresh Wasm instance. The release configuration took **1.32 s for 64 builds** of eight examples across both memory widths, optimization levels and debug settings. Separate Node launches took **17.49 s**. The measured speedup was **13.25×** for 64 builds, **8.96×** for 32 and **4.88×** for eight. These are batch timings including startup.

The chart shows individual builds. In the matched native comparison, Direct Wasm built the eight examples in **2.9–11.3 ms** (median **4.77 ms**) and `wtime-aot` produced standalone Linux x64 binaries in **6.9–32.1 ms** (median **14.96 ms**). The lower panels show guest execution time for the Wasm64 compiler on V8, wtime and wtime-aot.

![Everyday build times for the native and Wasm64 Goose compilers](bench/charts/everyday_dev_loop.svg)

*Eight official examples at `-O2` for the native compiler and two at `-O0` for the Wasm64 compiler. Both runs checked output byte for byte.* [Native compiler report](bench/results/2026-12-07/v2026.5-benchmarks/README.md) · [Batch, single-build and watch measurements](bench/results/2026-12-11/compiler-front-end/README.md)

### Large codebases & incremental rebuilds
A full `-O2` rebuild of the compiler to Wasm64 took **0.66 s** with native `goosew --jobs 8`. Running `goosew.wasm` inside wtime-aot took **2.29 s** cold or **1.83 s** with the compiler precompiled. Each run read the full source tree and emitted the same bytes. This workload needs a [larger memory64 limit](host/wtime-aot/README.md#rebuild-the-compiler-inside-wtime-aot). See the [Dec 11 measurements](bench/results/2026-12-11/cold-self-compile/README.md) for paired trials and machine load.

![Full self-compilation with native and Wasm-hosted goosew, plus large codebase builds](bench/results/2026-12-11/cold-self-compile/large_codebases_compile.svg)

In a separate [cold-build experiment](bench/results/2026-12-11/private-mappings/README.md), four workers copying inputs finished **1.12×** faster than the standard runner. Private mappings saved **660 MiB** of sampled peak physical memory versus copying but showed no consistent full-build advantage. A separate eight-worker trial with lighter engine optimization won five of eight cold pairs. These Linux prototypes use a special runner. Standard Wasm builds still use serial compiler dispatch.

In the [Dec 8 native build campaign](bench/results/2026-12-08/compile-speed-campaign/README.md), `--watch` and `--daemon` took **5.3–11.2 ms** for warm edits. Producing a native `selfhost` executable via wtime-aot took **1.19 s** (`-O2`, **27 ms** with a warm cache). Splitting C output with `--c-split-dir` accelerated incremental Clang builds **3.5×–11.9×**.

![Large codebase native binary builds (selfhost and squid-lang)](bench/results/2026-12-08/compile-speed-campaign/large_codebases_native.svg)

*Single-core `--check` CPU vs upstream Goose `v2026.5`: **0.49 s vs 36.99 s** (**75.3×**) on `selfhost` (`281 vs 613 MB` RSS) and **1.91 s vs 38.29 s** (**20.1×**) on `squid-lang` (`1,035 vs 2,074 MB` RSS · [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md)).*

<details><summary>Detailed compile-speed numbers &amp; report links</summary>

| Workload (`--jobs 8` unless noted) | `goosew` (Clang-23 `-O2`) | Report |
|---|---:|---|
| `selfhost` (`75.2k` LOC) — `--watch` / `--daemon` (`-O0` Wasm64) | **`5.3–6.6 ms`** `--watch` · **`6.2–6.3 ms`** `--daemon` (`1.7 ms` 0-edit) | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `squid-lang` (`169.7k` LOC) — `--watch` / `--daemon` hot-splice / body-cache | **`10.3–11.2 ms`** hot-splice (`3.3 ms` 0-edit) · **`72.4–76.9 ms`** body-cache | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| Full `selfhost` Wasm64 `-O2`, native compiler (1 / 8 jobs) | **`0.871 s`** / **`0.656 s`** | [Dec 11](bench/results/2026-12-11/cold-self-compile/README.md) |
| Full `selfhost` Wasm64 `-O2`, compiler on wtime-aot (cold / precompiled) | **`2.290 s`** / **`1.835 s`** | [Dec 11](bench/results/2026-12-11/cold-self-compile/README.md) |
| `selfhost` (`75.2k` LOC) — Wasm64 `-O0` and C emit (`-O0` / `-O2`) | **`0.472 s`** Wasm64 · **`0.479 s`** / **`0.556 s`** C emit | [Dec 8 campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `squid-lang` (`169.7k` LOC) — cold Wasm64 `-O0` / C emit `-O2` | **`1.979 s`** / **`2.235 s`** | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| 1-core `--check` CPU vs upstream `v2026.5` (`2026-12-07` ref) | **`0.49 s`** vs `36.99 s` (**`75.3×`**) `selfhost` · **`1.91 s`** vs `38.29 s` (**`20.1×`**) `squid-lang` | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `selfhost` (`75.2k` LOC) — zero-Clang `wtime-aot` ELF (`-O0` / `-O2`) | **`0.71 s`** / **`1.19 s`** cold · **`19.3 ms`** / **`27.3 ms`** warm `--cache-dir` | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| Split-C incremental Clang (`--c-split-dir`, `-O2`, 1-fn / 0-edit) | `selfhost` **`5.19 s`** / **`0.68 s`** (vs `8.07 s`) · `squid-lang` **`5.13 s`** / **`2.52 s`** (vs `17.82 s`) | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| Procedural multi-file throughput (`98.7k` / `246.8k` LOC, `-O0` Wasm) | **`49.2 / 106.1 ms`** (`2.01–2.32M LOC/s`) | [Throughput](bench/results/2026-11-26/compiler-throughput/README.md) |

</details>

### Single-threaded runtime speed
Fast builds do not sacrifice runtime speed: across six `-O2` kernels ([`2026-12-07` report](bench/results/2026-12-07/v2026.5-benchmarks/README.md)), zero-Clang `wtime-aot x64` beats both native Clang `-O2` binaries on **4 of 6** kernels, and `goosew` Native C stays within **0.5%–6.7%** of upstream Goose `v2026.5`:

![Example program runtime at -O2](bench/results/2026-12-07/v2026.5-benchmarks/runtime_examples.svg)

![Mandelbrot 2048x2048 runtime at -O2](bench/results/2026-12-07/v2026.5-benchmarks/runtime_mandelbrot.svg)

*CPU 7, 5 alternating rounds, 100% bit-exact output (`Wasmtime` measured in-process with `.cwasm`; all others whole-process native binaries).*

### Multithreaded Direct Wasm scaling
Running the **exact same 4.7 KiB `.wasm`** (`1536×1536` Mandelbrot + `4 MiB`/tile scratch, compiled in `3.4 ms` vs `69 ms` upstream Clang) across all hosts ([`2026-12-08` report](bench/results/2026-12-08/wasm-threads/README.md)):

![Multithreaded Wasm speedup (1 to 16 threads)](bench/results/2026-12-08/wasm-threads/wasm_threads_speedup.svg)

![8-core wall time: Mandelbrot 1536x1536](bench/results/2026-12-08/wasm-threads/wasm_threads_walltime.svg)

*On 8 physical cores, `goose-wtime-aot` reaches **87.9 ms** (**7.11×**, ahead of upstream Goose `v2026.5` at 91.0 ms) and **63.7 ms** at 16 threads (**9.82×** vs upstream 53.3 ms); safe-Rust `goose-wtime` reaches **6.6×** on a paired `256²` run. Typed-queue IPC (`10,000 × 1 KiB` at 4t): **4.0 ms** upstream, **11.8 ms** `wtime-aot` (`848k/s`), **13.3 ms** `wasmtime`, **70.2 ms** Node SAB follow-up (**82.6 ms** `--no-liftoff` vs **123 ms** prior `postMessage` baseline; `50k`-transfer steady state reaches ~`750k/s`). Private memory isolation (`8` simultaneous workers exceeding a `256 MiB`-max Wasm32 cap at `512 MiB` live): **21.2 ms** `wtime-aot` vs **14.5 ms** upstream.*

<details><summary>Detailed multithreading numbers vs upstream Goose v2026.5 (2026-12-08)</summary>

| Benchmark (`2026-12-08`, bit-exact checksums) | Upstream Goose `v2026.5` (`clang -O2`) | `goosew` Native C (`clang -O2`) | `goose-wtime-aot` (W32 / W64) | `goose-wasmtime` (W32 / W64) | Node / `host/web` (`--no-liftoff`) | Safe-Rust `goose-wtime` |
|---|---:|---:|---:|---:|---:|---:|
| **Mandelbrot `1536²` + `4 MiB`/tile** (`1t → 8t → 16t`) | `607.1 → 91.0 → 53.3 ms` (`11.38×`) | `631.0 → 89.2 → 56.6 ms` (`11.16×`) | **`625.7 → 87.9 → 63.7 ms`** (`9.82×`) · `90.5 / 67.2 ms` | `661.2 → 97.5 → 72.5 ms` (`9.12×`) · `99.7 / 74.3 ms` | `828.0 → 172.2 → 147.6 ms` (`5.61×`) · `206.5 / 195.7 ms` | — |
| **Mandelbrot `256²` (`1t → 8t → 16t`, interpreter scale)** | `7.1 → 2.6 → 1.8 ms` | `7.5 → 2.6 → 2.6 ms` | `10.4 → 4.3 → 5.4 ms` (W32) | `12.2 → 5.8 → 6.1 ms` (W32) | — | **`443.8 → 73.6 → 67.5 ms`** (**`6.57×`** W32 / `6.70×` W64) |
| **Typed-queue IPC (`10,000 × 1 KiB` transfers, `4t`)** | `4.0 ms` (`2,469k/s`) | `4.9 ms` (`2,044k/s`) | `13.0 ms` · **`11.8 ms`** (`848k/s`) | `13.3 ms` (`751k/s`) · `16.7 ms` | `82.6 ms` (`70.2 ms` def.) · `121.5 ms` (`92.3 ms` def.) SAB follow-up (baseline `123.0` · `171.2 ms`) | `247.7 ms` (`8t`, `6.65×`) |
| **Memory isolation (`8` concurrent workers > module cap)** | `3.5 ms` (`32M`) · `14.5 ms` (`512M`) | `4.4 ms` · `17.4 ms` | **`5.0 ms`** (`32M`) · **`21.2 ms`** (`512M`) | `7.5 ms` · `33.8 ms` | `75.9 / 112.4 ms` · `94.0 / 127.8 ms` | `133.4 ms` (`32M`) |

</details>

### Self-hosting multithreaded compiler
Compiling **8 full copies of the `78.1k`-LOC compiler itself** (`selfhost/main.goose` -> Wasm64 `-O2`, `625k` total LOC, `73.4 MB` emitted, 100% SHA-256 bit-exact) inside one process using pure Goose `thread_fn` ([`2026-12-08` report](bench/results/2026-12-08/selfhost-threads/README.md)):

![8x Self-Compile at 8 Threads — Wall Time](bench/results/2026-12-08/selfhost-threads/selfhost_mt_walltime.svg)

![8x Self-Compile Speedup (1 to 8 Threads)](bench/results/2026-12-08/selfhost-threads/selfhost_mt_scaling.svg)

*Zero-Clang `goose-wtime-aot` x64 (Wasm32) finishes all 8 self-compiles in **2.34 s** (**4.79×** scaling, **1.14×** of upstream Goose `v2026.5` Clang `-O2` at **2.05 s** / **4.69×**), while compiling the compiler itself in **~1.5 s** (vs **3m 37s** upstream on `selfhost/main.goose`, or **37m 53s** on flattened `selfhost_mt.goose` due to an upstream `GrowOnlyShrinkAt` AST-walk bottleneck still present in `v2026.6`). Single self-compile wall times and the preserved intra-AST `thread_fn` parse experiment are in the [full report](bench/results/2026-12-08/selfhost-threads/README.md).*

---

## Documentation

| Topic | Link |
|---|---|
| Full CLI flags, targets, caching & embedding | [docs/GUIDE.md](docs/GUIDE.md) |
| Upstream Goose compatibility tracker | [docs/FEATURES.md](docs/FEATURES.md) |
| Browser runtime & `stdlib-web` (WebGL2, Audio, Web Workers) | [host/web/README.md](host/web/README.md) · [stdlib-web/README.md](stdlib-web/README.md) |
| Rust Wasm hosts (`wasmtime`, `wtime-aot`, safe-Rust `wtime`) | [host/rust/README.md](host/rust/README.md) · [host/wtime-aot/README.md](host/wtime-aot/README.md) · [host/wtime/README.md](host/wtime/README.md) |
| Self-hosted compiler, bootstrap, tests & examples | [selfhost/README.md](selfhost/README.md) · [tests/README.md](tests/README.md) · [examples/README.md](examples/README.md) |
| Contributing, Code of Conduct & Security | [CONTRIBUTING.md](CONTRIBUTING.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [SECURITY.md](SECURITY.md) |

---

## Appendix: Technical Notes & Caveats

- **Binary name (`goosew`):** Named `goosew` so it does not collide with upstream C++ `goose` on your `PATH`. Symlink or rename it if you prefer `goose`. `goosew fmt` and `goosew lsp` delegate to upstream `goose` on `PATH` (or `GOOSE_UPSTREAM`).
- **Portable Wasm64 compiler:** Releases also include `goosew-v2026.6-2-wasm64.wasm`, which runs anywhere Wasmtime runs (`python3 scripts/run_wasmtime.py goosew-v2026.6-2-wasm64.wasm -- --version`).
- **Diagnostics:** Includes source snippets, carets, typo suggestions, lifetime call stacks, `--error-format=text|json`, and `--color=auto|always|never`.
- **Direct Wasm threading model & caveats:**
  - Every worker runs in its **own fresh Wasm instance and private linear memory** (no Wasm Threads shared linear memory), so spawning threads never shrinks per-thread stacks or data regions.
  - Threaded `.wasm` modules automatically emit 7 `"goose"` imports (`hardware_threads`, `thread_spawn`, `thread_wait`, `qput`, `qget`, `qpoll`, `qlimit`) and 2 exports (`goose.packet_alloc`, `goose.worker`); non-threaded modules emit none (0-byte overhead). Reuse [`host/threads.rs`](host/threads.rs) (pure Rust, zero `unsafe`) or [`host/web/threads.js`](host/web/threads.js) (pure JS + JSPI) to embed the same ABI in custom hosts.
  - **Automatic JS queue transport (`scripts/run_wasm.mjs` & `host/web/threads.js`):** On the exact same `.wasm` binary, JS hosts automatically use a lazy-paged `SharedArrayBuffer` slab (`Atomics.wait` on workers, `Atomics.waitAsync` on main, direct Wasm-memory ↔ SAB copies, atomic FIFO spill-to-RPC) whenever `SharedArrayBuffer` + `Atomics.waitAsync` are available (always in Node and in COOP/COEP browsers), and fall back seamlessly to bidirectional zero-copy `ArrayBuffer` transferable `postMessage` RPC on non-COOP/COEP pages (or with `sharedQueue: false` / `GOOSE_SHARED_QUEUE=0`).
  - **Browser & Node JSPI requirement:** JS hosts require WebAssembly JSPI (`WebAssembly.Suspending` / `WebAssembly.promising`, enabled by default in modern Node/Chrome/V8).
  - **V8 Liftoff loop tiering caveat:** On long-running worker loops that stay inside a single `while true` worker function without returning (such as `mandelbrot_tiles.goose`), default V8 Liftoff can delay TurboFan tier-up at 2–4 threads (`394 ms` at 8t on Mandelbrot `1536²`). Passing `--no-liftoff` to Node avoids the stall (`172 ms` at 8t).
- **Foreign function (`extern fn`) ABI types:** Supports numerics (`i8`–`i64`, `u8`–`u64`, `f32`, `f64`), `bool`, slices (`T[:]`), references (`T&` / `const T&`, including growable `u8[>..]&` via `goose.reserve`), and aggregates by `const T&`, `T[:]`, or out-reference `T&`.
- **Upstream conformance & known gaps:** Releases are versioned `v<goose-version>-<n>` and track upstream Goose `v2026.6` (`052dc6ff`, `11,717 / 11,719` conformance rows passing, `6,940 / 6,940` split-native passing, `3,961 / 3,961` upstream rows passing, `0` unexpected failures). Only 2 documented 32-bit pointer-aliasing rows remain open in [`tests/conformance/known-gaps.json`](tests/conformance/known-gaps.json); `--wasm-memory64` has 3 documented 32-bit-limit contract rows in [`tests/conformance/known-gaps-memory64.json`](tests/conformance/known-gaps-memory64.json).
- **Benchmark provenance.** The dated reports record the builds, inputs, and timing methods for each comparison. The upstream comparisons use Clang `-O2` builds of Goose `v2026.5`. Earlier PGO reference runs are labeled in the archive below.

<details><summary>Full benchmark &amp; release evidence archive (<code>bench/results/</code> and <code>selfhost/results/</code>)</summary>

- [Omitting unused scoped Wasm publication calls on V8 and wtime (2026-12-11)](bench/results/2026-12-11/wasm-publication-elision/README.md)
- [Snapshot 91 (`v2026.6-2`) release qualification (JS `SharedArrayBuffer` queue transport & bidirectional zero-copy transferables, upstream `#502` documentation) (2026-12-08)](selfhost/results/2026-12-08/snapshot-91/README.md)
- [Snapshot 90 (`v2026.6-1`) release qualification (Goose `v2026.6` coroutines & linear handles, Direct Wasm multithreading, `--watch`/`--daemon` speedups) (2026-12-08)](selfhost/results/2026-12-08/snapshot-90/README.md)
- [Self-hosting multithreaded Direct Wasm benchmarks (`wtime-aot x64`: `4.79×` scaling, `2.34 s` vs `2.05 s` upstream) (2026-12-08)](bench/results/2026-12-08/selfhost-threads/README.md)

- [Direct Wasm multi-instance threading vs upstream Goose `v2026.5`: scaling, typed-queue IPC & private memory isolation (2026-12-08)](bench/results/2026-12-08/wasm-threads/README.md)
- [4-Pillar compilation-speed campaign (`v2026.5-4` → `b7da7ec`: `5–11 ms` hot-splice `--watch`/`--daemon`, cold lifetimes, `--c-split-dir` & preserved rejected parallel-TC study) (2026-12-08)](bench/results/2026-12-08/compile-speed-campaign/README.md)
- [Snapshot 89 (`v2026.5-4`) release qualification (`−9,455` LOC compiler cleanup, `−19.0%` frozen seed C, `−8.3%` binary, macOS `G_ASM_SYM` fix) (2026-12-07)](selfhost/results/2026-12-07/snapshot-89/README.md)
- [Snapshot 88 (`v2026.5-3`) release qualification (`-O2` parity, `forced0` parity, upstream `v2026.5` self-compile) (2026-12-07)](selfhost/results/2026-12-07/snapshot-88/README.md)
- [`goosew` (`1926dd6`) vs upstream Goose `v2026.5` benchmarks: `-O2` runtime parity, `169.7k`-LOC `squid-lang@c5f37457`, `selfhost` & `wtime-aot` ELF (2026-12-07)](bench/results/2026-12-07/v2026.5-benchmarks/README.md)
- [`goosew v2026.5-2` vs upstream Goose `v2026.5` benchmarks: Direct Wasm, zero-Clang `wtime-aot` ELF, runtime, `selfhost` & `squid-lang` (2026-12-06)](bench/results/2026-12-06/v2026.5-benchmarks/README.md)
- [`goosew v2026.5-2` vs upstream Goose `v2026.5` initial benchmark run (2026-12-04)](bench/results/2026-12-04/v2026.5-benchmarks/README.md)
- [Snapshot 87 (`v2026.5-2`) release qualification & PGO reference (2026-12-04)](selfhost/results/2026-12-04/snapshot-87/README.md)
- [Snapshot 86 (`v2026.5-1`) Goose `v2026.5` parity & release qualification (2026-12-04)](selfhost/results/2026-12-04/snapshot-86/README.md)
- [`goosew` compile-time breakthrough: single-pass C analysis, zero-copy parallel validation & local/SCC settlement (2026-12-04)](bench/results/2026-12-04/goosew-compile-speed/README.md)
- [Native C compile-time breakthrough: `2.94×–3.74×` faster Clang `-O0`, `−8.3%` to `−12.2%` faster Clang `-O2`, 0 runtime regression (2026-12-04)](bench/results/2026-12-04/clang-compile-speed/README.md)
- [Snapshot 85 (`v2026.4-16`) release qualification (2026-12-03)](selfhost/results/2026-12-03/snapshot-85/README.md)
- [Multi-core parallel cold lifetime validation (`life_par_validate`) (2026-12-03)](bench/results/2026-12-03/parallel-lifetime-validation/README.md)
- [Native pool freelist storage and Squid cold compile measurements (2026-12-11)](bench/results/2026-12-11/native-pool-buffers/README.md)
- [Lazy `g_pool_init` virtual region mapping (`6.34×` faster `squidc --help`) (2026-12-03)](bench/results/2026-12-03/lazy-pool-regions/README.md)
- [Native C backend hotspots & cold `g_initialize` (2026-12-03)](bench/results/2026-12-03/c-backend-and-cold-init/README.md)
- [Demand-driven native C preamble pruning (`−92.6%` to `−95.2%` smaller preambles) (2026-12-03)](bench/results/2026-12-03/dead-preamble-pruning/README.md)
- [Watch checked-body replay, per-path arena compaction & direct-AOT caching (`v2026.4-14`) (2026-12-02)](bench/results/2026-12-02/roadmap-batches/README.md)
- [Optimizer prepass, cold lifetime memos & resident `--watch` replay (`v2026.4-13`) (2026-12-02)](bench/results/2026-12-02/compile-speed-main/README.md)
- [`squid-lang` rebuilds: warning-cache replay, x86 SHA-NI & resident `--watch` (2026-11-29)](bench/results/2026-11-29/blot2-rebuilds/README.md)
- [Compile-speed campaign & Linux inotify editor-save measurements (2026-11-29)](bench/results/2026-11-29/compile-speed-campaign/README.md)
- [Snapshot 80 follow-ups: edit-to-Fibonacci turnaround (2026-11-29)](bench/results/2026-11-29/snapshot80-followups/README.md)
- [Per-island incremental lifetime cache (`is_*.isl`) & architecture study (`v2026.4-9`) (2026-11-28)](bench/results/2026-11-28/arch-parallel-incremental/README.md)
- [Compile-time perf (`v2026.4-9`): ARX cache identity & parallel `.life` hit (2026-11-28)](bench/results/2026-11-28/compile-time-perf/README.md)
- [Sub-second `squid-lang` turnaround & `wtime-aot x64` codegen (`v2026.4-7`) (2026-11-28)](bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/README.md)
- [`wtime-aot` integration & Direct Wasm codegen / BCE (2026-11-28)](bench/results/2026-11-28/wtime-aot-and-codegen/README.md)
- [Four-levers optimization campaign (2026-11-27)](bench/results/2026-11-27/four-levers-campaign/README.md)
- [Lifetime optimization campaign (2026-11-27)](bench/results/2026-11-27/lifetime-campaign/README.md)
- [`squid-lang` `98f277f2` turnaround campaign (2026-11-27)](bench/results/2026-11-27/blot2-turnaround/README.md)
- [Multi-core compiler throughput campaign (`2.32M LOC/s`) (2026-11-26)](bench/results/2026-11-26/compiler-throughput/README.md)
- [Production runtime speed with `wtime-aot` `v0.1.5` (2026-11-25)](bench/results/2026-11-25/runtime-with-wtime/README.md)
- [Release `v2026.4-5` qualification & chart provenance (2026-11-25)](bench/results/2026-11-25/release-v2026.4-5/README.md)
- [`squid-lang` `98f277f2` Direct Wasm64 + fast `goose-wasmtime` & `goose-wtime` turnaround (2026-11-25)](bench/results/2026-11-25/blot2-head-98f277f2/README.md)
- [Release `v2026.4-4` head-to-head vs `v2026.4-3` & upstream C++ Goose (2026-11-25)](bench/results/2026-11-25/release-v2026.4-4/README.md)
- [Direct Wasm64 codegen speedups & preserved rejected experiments (2026-11-25)](bench/results/2026-11-25/wasm64-codegen/README.md)
- [Direct Wasm64 `squid-lang` (`cb1e9e15`) on pure-Rust `wtime` (2026-11-25)](bench/results/2026-11-25/blot2-wtime-wasm64/README.md)
- [Release `v2026.4-3` head-to-head vs `v2026.4-2` & upstream C++ Goose (2026-11-25)](bench/results/2026-11-25/release-v2026.4-3/README.md)
- [`squid-lang` lifetime checker algorithmic redesign (2026-11-25)](bench/results/2026-11-25/blot2-lifetime-algo/README.md)
- [Release `v2026.4-2` head-to-head vs `v2026.4-1` & upstream C++ Goose (2026-11-24)](bench/results/2026-11-24/release-v2026.4-2/README.md)
- [Release `v2026.4-1` head-to-head vs upstream C++ Goose (2026-11-24)](bench/results/2026-11-24/release-v2026.4-1/README.md)
- [`squid-lang` class-keyed lifetime checker speedups (2026-11-24)](bench/results/2026-11-24/blot2-lifetime-speed/README.md)
- [`squid-lang` `l.alts` compaction & default-2 GiB `6ad5fbb` native build (2026-11-24)](bench/results/2026-11-24/blot2-alts-compaction-and-6ad5fbb/README.md)
- [C-host library interface & native `squid-lang` `cb1e9e15` build (2026-11-24)](bench/results/2026-11-24/blot2-chost-and-native-build/README.md)
- [Wasm compaction, dead mark elimination & `wtime-aot` evaluation (2026-11-23)](bench/results/2026-11-23/wasm-peephole-wtime-aot-and-refresh/README.md)
- [Native C codegen gap closed vs upstream C++ Goose (2026-11-23)](bench/results/2026-11-23/native-c-codegen-gap/README.md)

</details>
