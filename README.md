# Goose to Wasm

**A fast, self-hosted [Goose](https://github.com/aardappel/goose) compiler built for rapid edit-compile-run development.**

Compile Goose directly to **WebAssembly in milliseconds** — with no C compiler in your dev loop — and compile the exact same code to **native binaries or C libraries** when you ship.

**[Latest release: `v2026.5-4`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.5-4)** (tracks upstream Goose `v2026.5`) · **[Play all 9 official Goose examples in your browser](https://mewhhaha.github.io/goose-to-wasm/)** (WebGL2 + Web Audio + JSPI) · **[Compatibility tracker](docs/FEATURES.md)**

![Self-compiling the 75k-LOC Goose compiler (-O2): 0.55 s Direct Wasm64 (129× faster) with 5.3 ms --watch / 6.3 ms --daemon warm edits, 1.19 s zero-Clang wtime-aot x64 native ELF (60× faster, 27 ms warm), and 8.07 s split Clang 23 (0.68 s --c-split-dir warm) vs 71.44 s upstream Goose v2026.5 native Clang.](bench/results/2026-12-08/compile-speed-campaign/readme_overview.svg)

<details><summary>Key metrics at a glance</summary>

| Metric | `goosew` (unprofiled Clang-23 `-O2`, Ryzen 7 7800X3D) | Upstream C++ Goose (`v2026.5`) |
|---|---|---|
| **Self-compilation (`selfhost/`, `75.2k` LOC, `-O2`)** | **`0.55 s`** Direct Wasm64 (**`129×`**) · **`1.19 s`** `wtime-aot x64` ELF (**`60×`**, **`27 ms`** warm) · **`8.07 s`** 8u Clang (**`8.9×`**, **`0.68 s`** `--c-split-dir` warm) · **`5.3 ms`** `--watch` / **`6.3 ms`** `--daemon` (**`1.7 ms`** 0-edit) | **`71.44 s`** native Clang (`37.1 s` C emit + `34.4 s` Clang, warm runtime, `rc=0`, bit-exact, `2026-12-07` ref) |
| **Full `selfhost` `--check` (`75.2k` LOC, 1-core)** | **`0.49 s`** `wait4` CPU (`281 MB` RSS, `rc=0`) | `36.99 s` CPU (`613 MB` RSS, `rc=0`, **`75.3×` slower**) |
| **Everyday `-O2` dev builds (8 examples)** | **`2.9–11.3 ms`** Direct Wasm (median **`4.77 ms`**, **`18.9×`**) · **`7.4–8.1 ms`** warm / **`14.96 ms`** cold `wtime-aot x64` ELF (**`6.0×–11.5×`**) | `54.9–189.1 ms` (median `90.4 ms`, Clang 23, warm runtime) |
| **Large codebase (`squid-lang`, `169.7k` LOC)** | **`10.3–11.2 ms`** hot-splice `--watch`/`--daemon` (**`3.3 ms`** 0-edit) · **`72–77 ms`** body-cache fallback · **`1.98 s`** Wasm64 `-O0` · **`1.91 s`** 1-core CPU check (`1,035 MB` RSS) | `38.29 s` CPU check (`2,074 MB` RSS, **`20.1×` slower**) |
| **Multi-core throughput (`--jobs`)** | **`2.01–2.32M LOC/s`** wall (bit-identical across threads) | Single-threaded |
| **Zero-Clang native ELF (`wtime-aot`)** | **`0.71 s`** (`-O0`) / **`1.19 s`** (`-O2`) `selfhost` (**`19–27 ms`** warm `--cache-dir`) · beats Clang `-O2` on **4/6** kernels | Requires Clang + linker |
| **Native Clang C builds (`-O0`/`-O2`)** | **`0.84 s`** 1-fn / **`0.58 s`** 0-edit (`selfhost` `-O0` `--c-split-dir`) · **`0.68 s`** 0-edit (`selfhost` `-O2`) · **`5.13 s`** 1-fn / **`2.52 s`** 0-edit (`squid-lang` `-O2`, `64/66` hits) | Monolithic single-TU C output (`71.44 s` e2e on `selfhost`) |
| **Upstream conformance (`v2026.5`)** | **`11,489 / 11,491`** (`0` unexpected · **`6,712 / 6,712`** split-native · **`11,491 / 11,491`** `forced0` class lifetimes) | Sole language reference (no dialect fork) |

</details>

---

## Quick Start

### Option 1: Download a prebuilt release (`v2026.5-4`)

Every archive from [Releases](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.5-4) includes `goosew`, `stdlib`, `stdlib-web`, and `host/web`:

| Platform | Archive |
|---|---|
| Linux x64 | `goose-to-wasm-v2026.5-4-linux-x64.tar.gz` |
| macOS Apple Silicon | `goose-to-wasm-v2026.5-4-macos-arm64.tar.gz` |
| macOS Intel | `goose-to-wasm-v2026.5-4-macos-x64.tar.gz` |
| Windows x64 | `goose-to-wasm-v2026.5-4-windows-x64.zip` |
| Portable Wasm64 | `goose-to-wasm-v2026.5-4-wasm.tar.gz` · `goosew-v2026.5-4-wasm64.wasm` |

```sh
# Linux / macOS
tar -xzf goose-to-wasm-v2026.5-4-linux-x64.tar.gz
export PATH="$PWD/goose-to-wasm-v2026.5-4-linux-x64/bin:$PATH"
goosew --version
# goose-to-wasm v2026.5-4 (Goose v2026.5)
```

```powershell
# Windows (PowerShell)
Expand-Archive goose-to-wasm-v2026.5-4-windows-x64.zip -DestinationPath .
$env:PATH = "$PWD\goose-to-wasm-v2026.5-4-windows-x64\bin;$env:PATH"
goosew --version
```

```sh
# Portable Wasm64 compiler (runs anywhere Wasmtime runs)
python3 scripts/run_wasmtime.py goosew-v2026.5-4-wasm64.wasm -- --version
```

> **Binary name (`goosew`):** Named `goosew` so it does not collide with upstream C++ `goose` on your `PATH`. Symlink or rename it if you prefer `goose`.

### Option 2: Build from source

Requires Python 3 and a C compiler (`clang` default, or `gcc`), plus Node, Wasmtime, or [`host/wtime`](host/wtime/README.md) to run `.wasm` output.

```sh
python3 scripts/bootstrap.py --verify
export PATH="$PWD/build/bin:$PATH"
```

### Everyday commands

```sh
# Built-in Goose language & CLI cheatsheet
goosew guide                  # or `goosew guide --cheatsheet`, `--list`, `<topic>`

# Fast type & lifetime check (--error-format=json and --color supported)
goosew --check examples/sorting.goose

# Instant dev compile & run via Direct Wasm (no C toolchain)
goosew examples/squares.goose -O2 -o squares.wasm --run
# Pick a runner explicitly: --runner auto|wasmtime|winch|wtime-aot|wtime-aot-fast|wtime|node

# Watch mode or local Unix-socket daemon: sub-10ms bit-exact incremental rebuilds
goosew main.goose --watch --jobs 8 -O0 -o build/main.wasm
goosew main.goose --daemon --jobs 8 -O0 -o build/main.wasm   # or GOOSEW_DAEMON=1
goosew --daemon-status && goosew --daemon-stop

# Content-addressed split C units for fast incremental native Clang builds
goosew main.goose --target c -O2 --c-split-dir build/units --jobs 8

# Formatter and language server (delegates to upstream `goose` on PATH / GOOSE_UPSTREAM)
goosew fmt - < main.goose
goosew lsp

# Zero-Clang static x64 / AArch64 binary via wtime-aot
goosew examples/squares.goose --target aot-x64 -O2 -o squares --run
goosew examples/squares.goose --target aot-aarch64 --wasm-memory64 -O2 -o squares-arm64

# Ship a native binary via C (or with C sidecar build files)
goosew examples/squares.goose --target c -O2 --run
python3 scripts/goose_wasm.py build main.goose --backend native --build-file main.build -o build/app

# Embed in a C / C++ / Rust host (exports + C header, no -rdynamic/-ldl)
goosew --emit-runtime goose_runtime.c
goosew app.goose --header app.h -O2 -o app.c
```

See [docs/GUIDE.md](docs/GUIDE.md) for `--cache-dir`, `--jobs`, `--wasm-memory64`, `--library`, `--shared`, `--stack-reserve`, sidecar `.build` files, and Binaryen compaction.

---

## Choosing a Target

| | Direct Wasm (`--target wasm-direct`, default) | Native AOT (`--target aot-x64` / `aot-aarch64`) | Native C (`--target c` / `--backend native`) |
|---|---|---|---|
| **Best for** | Instant edit-run dev loops, large-project iteration, browsers/sandboxes | Zero-Clang static Linux `x64`/`aarch64` binaries & hosted Wasm64 AOT (`goose-wtime-aot`) | Production binaries, servers, maximum single-thread speed, C libraries |
| **Build time (examples)** | **`2.9–11.3 ms`** (no C compiler needed) | **`6.9–32.1 ms`** (`wtime-aot`, zero LLVM/Clang) | `69–123 ms` (`-O0`) / `81–402 ms` (`-O2`, cached runtime + Clang) |
| **Build time (`selfhost`, `75.2k` LOC)** | **`0.47 s`** (`-O0`) / **`0.55 s`** (`-O2`) cold · **`5.3–6.3 ms`** `--watch`/`--daemon` | **`0.71 s`** (`-O0`) / **`1.19 s`** (`-O2`) cold · **`19–27 ms`** warm `--cache-dir` | **`0.48–0.56 s`** C emit · **`0.84 s`** 1-fn `-O0` / **`0.68 s`** 0-edit `-O2` (`--c-split-dir`) · **`8.07 s`** 8u `-O2` cold |
| **Runtime** | Near-native in Wasmtime (`host/rust`), `goose-wtime-aot`, safe-Rust `wtime`, or browsers | Zero-`libc` static ELF (beats Clang `-O2` on `sorting`, `sieve`, `maze`, `mandelbrot`) | Within `0.5%–6.7%` of upstream Goose `v2026.5` `-O2` across all 6 kernels (`sorting` `+1.2%`, `life` `+3.7%`, `mandelbrot` `+0.5%`) |
| **Features** | Core language, multi-instance threads & typed queues (no `SharedArrayBuffer`), root structs, `reusable[]` slice pools, `defer`, `const if`, `env.*` imports, memory32 & memory64 | Standalone Wasm32/Wasm64 + Goose OS/JSON imports (`--allow-files`), plus C-host projects via `host/wtime-aot` | Everything in Direct Wasm plus native `pthread` runtime, stdlib `slice_pool` C externs, `--header`, `--shared` |

---

## Benchmarks

All numbers below come from dated reports on an AMD Ryzen 7 7800X3D (8C/16T) Linux host with bit-exact output verification (unprofiled monolithic Clang-23 `-O2` `goosew`, `2026-12-08` campaign & `2026-12-07` upstream `v2026.5` reference runs; earlier `v2026.5-2` PGO\* runs remain archived under `2026-12-06`).

### 1. Everyday dev loop

Skipping Clang and the system linker turns `-O2` builds on everyday Goose programs into milliseconds — **`2.9–11.3 ms`** for Direct Wasm (median **`4.77 ms`**, **`18.9×` faster**) and **`6.9–32.1 ms`** for standalone native Linux x64 ELFs via zero-Clang [`wtime-aot`](https://github.com/mewhhaha/wtime) (median **`14.96 ms`**, **`6.0×` faster native-to-native**), vs `54.9–189.1 ms` (median `90.4 ms`) with upstream Goose **`v2026.5`** `build --cc clang -O2` and a pre-warmed runtime cache:

![Everyday dev loop: goosew wtime-aot x64 native ELF and Direct Wasm vs upstream Goose v2026.5](bench/results/2026-12-07/v2026.5-benchmarks/everyday_dev_loop.svg)

### 2. Large codebases, sub-10 ms incremental rebuilds & native builds

`goosew` parallelizes lexing, parsing, lifetime validation, optimization, and Wasm/C emission (`--jobs auto` default) with **100% SHA-256 bit-identical output** across thread counts (`--jobs 1..16`), and pairs O(edited-fn) resident `--watch` / local Unix-socket `--daemon` with bit-exact Wasm hot-splice, modular cold lifetimes, zero-Clang `wtime-aot` static ELF builds (`--cache-dir`), and content-addressed `--c-split-dir` Clang builds across **`selfhost` (`75.2k` LOC)** and **`squid-lang` (`169.7k` LOC)**:

![Large real-world Goose codebases: selfhost and squid-lang (goosew vs upstream Goose v2026.5)](bench/results/2026-12-08/compile-speed-campaign/large_codebases.svg)

<details><summary>Numbers &amp; source links</summary>

| Workload (`--jobs 8` unless noted, Ryzen 7 7800X3D) | Unprofiled Clang-23 `-O2` | Source |
|---|---:|---|
| Procedural multi-file → Direct Wasm `-O0` (`98.7k` / `246.8k` LOC) | **`49.2 / 106.1 ms`** (`2.01–2.32M LOC/s`) | [Throughput](bench/results/2026-11-26/compiler-throughput/README.md) |
| `selfhost` (`75.2k` LOC) — resident `--watch` / one-shot `--daemon` (`-O0` Wasm64, bit-exact) | **`5.3–6.6 ms`** `--watch` · **`6.2–6.3 ms`** `--daemon` (**`1.7 ms`** 0-edit) | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `squid-lang` (`169.7k` LOC) — hot-splice `--watch` / `--daemon` (`native_asset_numbers.goose`) | **`10.3–10.6 ms`** `--watch` · **`11.0–11.2 ms`** `--daemon` (**`3.3 ms`** 0-edit) | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `squid-lang` (`169.7k` LOC) — body-cache `--watch` / `--daemon` (`compile.goose`) | **`72.4–73.3 ms`** `--watch` · **`76.2–76.9 ms`** `--daemon` (**`3.8 ms`** 0-edit) | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `selfhost` (`75.2k` LOC) — cold Wasm64 (`-O0` / `-O2`) & C emit (`-O0` / `-O2`) | **`0.472 s`** / **`0.553 s`** Wasm64 · **`0.479 s`** / **`0.556 s`** C emit | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `squid-lang` (`169.7k` LOC) — cold Wasm64 `-O0` / C emit `-O0` / C emit `-O2` | **`1.979 s`** / **`2.076 s`** / **`2.235 s`** | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| Single-core `--check` CPU (`wait4`) vs upstream `v2026.5` (`2026-12-07` ref) | **`0.49 s`** vs `36.99 s` (**`75.3×`**) `selfhost` · **`1.91 s`** vs `38.29 s` (**`20.1×`**) `squid-lang` | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `selfhost` (`75.2k` LOC) — zero-Clang `wtime-aot` standalone ELF (`-O0` / `-O2` x64, cold / `--cache-dir`) | **`0.71 s`** / **`1.19 s`** cold · **`19.3 ms`** / **`27.3 ms`** warm cache | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `selfhost` (`75.2k` LOC) — `--c-split-dir` Clang 23 (`58` units, 1-fn edit / warm 0-edit vs 8u cold) | **`0.84 s`** / **`0.58 s`** (`-O0`, vs `1.59 s`) · **`5.19 s`** / **`0.68 s`** (`-O2`, vs `8.07 s`) | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |
| `squid-lang` (`169.7k` LOC) — `--c-split-dir` Clang 23 (`66` units, `-O2`, 1-fn / warm 0-edit vs 16u cold) | **`5.13 s`** (`64/66` hits, **`3.5×`**) / **`2.52 s`** (**`7.1×`**) vs `17.82 s` cold | [`2026-12-08` campaign](bench/results/2026-12-08/compile-speed-campaign/README.md) |

</details>

### 3. Production runtime speed

Fast dev builds do not trade away production speed. Across six `-O2` kernels on CPU 7 (100% bit-exact output; see the [2026-12-07 `v2026.5` report](bench/results/2026-12-07/v2026.5-benchmarks/README.md)), zero-LLVM [`wtime-aot`](https://github.com/mewhhaha/wtime) `x64` (`6.9–32.1 ms` builds) beats **both** native Clang `-O2` binaries on **4 of 6** kernels (`sorting`, `sieve`, `maze`, and strict IEEE-754 `mandelbrot`), while `goosew` native Clang `-O2` stays within **`0.5%–6.7%`** of upstream Goose **`v2026.5`** across all six kernels (`sorting` `+1.2%`, `life` `+3.7%`, `mandelbrot` `+0.5%`):

![Compiled program runtime at -O2: goosew vs upstream Goose v2026.5](bench/results/2026-12-07/v2026.5-benchmarks/runtime_speed.svg)

### 4. Multi-instance Direct Wasm multithreading

Unmodified Goose concurrency (`thread_fn`, `hardware_threads()`, `thread_spawn`, `thread_spawn_contained`, `thread_wait`, `qput`, `qget`, `qpoll`, `qlimit`) compiles directly to **Wasm32 and Wasm64** without Wasm Threads or `SharedArrayBuffer` linear memory — every worker runs in its own private Wasm instance and linear memory so per-thread stacks and regions never shrink, while the host chooses concurrency (`--threads N` / `GOOSE_THREADS`) on the **exact same `.wasm` binary** across `goose-wtime-aot`, `goose-wasmtime`, safe-Rust `goose-wtime`, Node (`worker_threads`), and browsers (`host/web` Web Workers + JSPI). Against **upstream Goose `v2026.5`** (`build --cc clang -O2`, warm runtime cache) on the exact same `1536×1536` Mandelbrot + `4 MiB`/tile scratch program (`4.7 KiB` `.wasm` built in `3.4 ms` vs `69 ms` upstream / `92.6 KiB`; see the [2026-12-08 Direct Wasm threading report](bench/results/2026-12-08/wasm-threads/README.md)), `goose-wtime-aot` reaches **`87.9 ms`** on 8 physical cores (**`7.11×`**, ahead of upstream Goose `v2026.5` at `91.0 ms` and `goosew` Native C at `89.2 ms`) and **`63.7 ms`** at 16 threads (**`9.82×`** vs upstream `53.3 ms`), while `goose-wasmtime` reaches **`97.5 ms`** (`6.78×`) / **`72.5 ms`** (`9.12×`):

![Direct Wasm multi-instance threading scaling vs upstream Goose v2026.5 across wtime-aot, wasmtime, wtime, Node, and host/web](bench/results/2026-12-08/wasm-threads/wasm_threads_scaling.svg)

<details><summary>Multithreading numbers vs upstream Goose v2026.5 (2026-12-08)</summary>

| Benchmark (`2026-12-08`, Ryzen 7 7800X3D 8C/16T, bit-exact checksums) | Upstream Goose `v2026.5` (`clang -O2`) | `goosew` Native C (`clang -O2`) | `goose-wtime-aot` (W32 / W64) | `goose-wasmtime` (W32 / W64) | Node / `host/web` (`--no-liftoff`) | Safe-Rust `goose-wtime` |
|---|---:|---:|---:|---:|---:|---:|
| **Mandelbrot `1536²` + `4 MiB`/tile** (`1t → 8t → 16t`) | `607.1 → 91.0 → 53.3 ms` (`11.38×`) | `631.0 → 89.2 → 56.6 ms` (`11.16×`) | **`625.7 → 87.9 → 63.7 ms`** (`9.82×`) · `90.5 / 67.2 ms` | `661.2 → 97.5 → 72.5 ms` (`9.12×`) · `99.7 / 74.3 ms` | `828.0 → 172.2 → 147.6 ms` (`5.61×`) · `206.5 / 195.7 ms` | — |
| **Mandelbrot `256²` (`1t → 8t → 16t`, interpreter scale)** | `7.1 → 2.6 → 1.8 ms` | `7.5 → 2.6 → 2.6 ms` | `10.4 → 4.3 → 5.4 ms` (W32) | `12.2 → 5.8 → 6.1 ms` (W32) | — | **`443.8 → 73.6 → 67.5 ms`** (**`6.57×`** W32 / `6.70×` W64) |
| **Typed-queue IPC (`10,000 × 1 KiB` transfers, `4t`)** | `4.0 ms` (`2,469k/s`) | `4.9 ms` (`2,044k/s`) | `13.0 ms` · **`11.8 ms`** (`848k/s`) | `13.3 ms` (`751k/s`) · `16.7 ms` | `123.0 ms` · `171.2 ms` (`postMessage` + JSPI) | `247.7 ms` (`8t`, `6.65×` vs `1t`) |
| **Memory isolation (`8` concurrent workers > module cap)** | `3.5 ms` (`32M`) · `14.5 ms` (`512M`) | `4.4 ms` · `17.4 ms` | **`5.0 ms`** (`32M > 16M cap`) · **`21.2 ms`** (`512M > 256M cap`) | `7.5 ms` · `33.8 ms` | `75.9 / 112.4 ms` · `94.0 / 127.8 ms` | `133.4 ms` (`32M > 16M cap`) |

*Full raw samples, artifact SHA-256s, and V8 default Liftoff+JSPI vs `--no-liftoff` analysis: [`bench/results/2026-12-08/wasm-threads/README.md`](bench/results/2026-12-08/wasm-threads/README.md).*

</details>

---

## Multithreaded Direct Wasm (Host-Controlled Threads)

Write ordinary upstream Goose concurrency (`thread_fn`, `hardware_threads()`, `thread_spawn`, `thread_spawn_contained`, `thread_wait`, `qput`, `qget`, `qpoll`, `qlimit`) and compile **once** — no flags, no plugins, and no `SharedArrayBuffer` / COOP+COEP headers:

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

Compile once and let any host choose the concurrency at run time (`--threads N` or `GOOSE_THREADS`) on the **exact same `.wasm` binary**:

```sh
# Compile once (Wasm32 default, or add --wasm-memory64)
goosew jobs.goose -O2 -o jobs.wasm

# Run the same jobs.wasm across Rust and Node hosts (1 thread or N threads)
host/rust/target/release/goose-wasmtime --threads 1 jobs.wasm    # threads=1 sum=338350
host/rust/target/release/goose-wasmtime --threads 4 jobs.wasm    # threads=4 sum=338350
host/wtime-aot/target/release/goose-wtime-aot --threads 4 jobs.wasm
host/wtime/target/release/goose-wtime --threads 4 jobs.wasm      # #![forbid(unsafe_code)]
node scripts/run_wasm.mjs --threads 4 jobs.wasm                  # Node worker_threads + JSPI
```

In a browser (real Web Workers + WebAssembly JSPI, zero `SharedArrayBuffer` required):

```js
import { runGoose } from "./host/web/index.js";

const bytes = await fetch("./jobs.wasm").then((r) => r.arrayBuffer());
const res = await runGoose(bytes, { threads: 4 }); // or { threads: 4, workers: false } for in-process JSPI
console.log(res.stdout); // threads=4 sum=338350
```

**How it works / embedding in your own host:** Threaded modules automatically emit 7 `"goose"` imports (`hardware_threads`, `thread_spawn`, `thread_wait`, `qput`, `qget`, `qpoll`, `qlimit`) and 2 exports (`goose.packet_alloc`, `goose.worker`); non-threaded modules emit none (0-byte overhead). Each worker runs in its own fresh Wasm instance with its own private linear memory so stacks and regions never shrink. Reuse [`host/threads.rs`](host/threads.rs) (pure Rust, zero `unsafe`) or [`host/web/threads.js`](host/web/threads.js) (pure JS + JSPI) to wire the same ABI into any custom host.

---

## Foreign C Functions as Wasm Host Imports

Goose `extern fn` declarations lower directly to standard WebAssembly imports in module **`"env"`** (`(import "env" "<name>" (func ...))`), so C-backed projects run in Wasm without changing Goose source:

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

Supported Wasm ABI types: numerics (`i8`–`i64`, `u8`–`u64`, `f32`, `f64`), `bool`, slices (`T[:]`), and references (`T&` / `const T&`, including growable `u8[>..]&` via `goose.reserve`). Aggregates can be passed by `const T&`, `T[:]`, or out-reference `T&`.

---

## Diagnostics

Diagnostics include source snippets, `^~~~` carets, `--error-format=text|json`, `--color=auto|always|never`, generic/stdlib instantiation backtraces, consolidated missing `match` variants and struct fields, typo suggestions, and lifetime call stacks:

```text
app.goose:3:19: error: no overload matches this call's argument types and count: `add(i64, const u8[:])`
   3 | fn main() { print(add(1, "oops")); }
     |                   ^~~
  note: candidate `fn add(a: f64, b: f64) -> f64` at app.goose:2:4 (argument 2 `b`: got `const u8[:]`, expected `f64`)
  note: candidate `fn add(a: i64, b: i64) -> i64` at app.goose:1:4 (argument 2 `b`: got `const u8[:]`, expected `i64`)
```

---

## Compatibility & Documentation

Releases are versioned **`v<goose-version>-<n>`** (currently **`v2026.5-4`**) and strictly track upstream [Goose](https://github.com/aardappel/goose) **`v2026.5`** as the sole language reference (`11,489 / 11,491` conformance rows passing, `6,712 / 6,712` **100%** split-native passing, `11,491 / 11,491` `forced0` class-lifetime passing, `0` unexpected failures — only 2 documented wasm32 rows remain in `tests/conformance/known-gaps.json`).

| Topic | Documentation |
|---|---|
| CLI flags, `--cache-dir`, `--watch`, targets & compaction | [docs/GUIDE.md](docs/GUIDE.md) |
| Native Rust Wasmtime host (Winch `--fast-jit`, `.cwasm`, C-host imports) | [host/rust/README.md](host/rust/README.md) |
| Native `wtime-aot` host (zero-LLVM x64 AOT, `--fast`, `--cache`, `--inc-cache`) | [host/wtime-aot/README.md](host/wtime-aot/README.md) |
| Safe-Rust `wtime` host (`#![forbid(unsafe_code)]`, Wasm32/Wasm64) | [host/wtime/README.md](host/wtime/README.md) |
| Browser runtime & drop-in `stdlib-web` (WebGL2, Audio, JSPI) | [host/web/README.md](host/web/README.md) · [stdlib-web/README.md](stdlib-web/README.md) |
| Upstream Goose compatibility tracker | [docs/FEATURES.md](docs/FEATURES.md) |
| Self-hosted compiler, frozen seed & bootstrap | [selfhost/README.md](selfhost/README.md) |
| Conformance, qualification & runnable examples | [tests/README.md](tests/README.md) · [examples/README.md](examples/README.md) |
| Contributing, Code of Conduct & Security | [CONTRIBUTING.md](CONTRIBUTING.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [SECURITY.md](SECURITY.md) |

### Benchmark & release evidence archive

<details><summary>All dated compiler, runtime, and release studies under <code>bench/results/</code> and <code>selfhost/results/</code></summary>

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
