# Goose to Wasm

`goosew` compiles [Goose](https://github.com/aardappel/goose) directly to WebAssembly. Write a program once, run it in a browser or on the command line, and build a native executable or a C library from the same source. The compiler itself is written in Goose.

**[Try the browser demos](https://mewhhaha.github.io/goose-to-wasm/)** · [Download v2026.6-8](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-8) · [CLI guide](docs/GUIDE.md) · [Examples](examples/README.md) · [Benchmarks](#benchmarks)

The [v2026.6-8 Linux download](bench/results/2026-12-17/snapshot-97/README.md#published-linux-builds) compiled the frozen Goose compiler to portable Wasm64 in **460.33 ms** on a four-vCPU EPYC 7763. That’s **1,122×** the speed of [upstream Goose and Clang](bench/results/2026-12-17/snapshot-97/archive-2-upstream.json) building a Linux executable from the same sources in 516.66 seconds. All 30 builds on that guest cleared 1,000×. The same download reached **827×** on a Xeon 6973P-C.

![Direct Wasm64 compilation speed by machine for source builds and Linux downloads](bench/charts/direct_release.svg)

## Install

Download the [release archive](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-8) for Linux x64, macOS Apple silicon or Intel, or Windows x64. Keep the extracted directory together. It contains the compiler, standard libraries and JavaScript host. Building Wasm requires only `goosew`.

On Linux, run these commands from your downloads directory. On macOS, replace `linux-x64` in both commands with `macos-arm64` or `macos-x64`.

```sh
tar -xzf goose-to-wasm-v2026.6-8-linux-x64.tar.gz
cd goose-to-wasm-v2026.6-8-linux-x64
export PATH="$PWD/bin:$PATH"
goosew --version
```

<details>
<summary>Windows PowerShell</summary>

```powershell
Expand-Archive goose-to-wasm-v2026.6-8-windows-x64.zip -DestinationPath .
Set-Location goose-to-wasm-v2026.6-8-windows-x64
$env:PATH = "$PWD\bin;$env:PATH"
goosew --version
```

</details>

<details>
<summary>Build from source or run the portable compiler</summary>

From a source checkout with Python 3 and Clang or GCC, build the compiler and verify that it reproduces itself.

```sh
python3 scripts/bootstrap.py --verify
export PATH="$PWD/build/bin:$PATH"
```

The [portable Wasm64 bundle](https://github.com/mewhhaha/goose-to-wasm/releases/download/v2026.6-8/goose-to-wasm-v2026.6-8-wasm.tar.gz) lets you run the compiler itself in a Wasm engine. From the extracted bundle, with a memory64-capable Node installation, run `node scripts/run_wasm.mjs bin/goosew.wasm -- --version`.

For large builds from a source checkout, the [optional parallel Wasm compiler](selfhost/wasm-jobs/README.md) can run lifetime checks and code generation at the same time on wtime-aot and V8.

</details>

## Build your first program

Save this as `hello.goose` in the directory you just opened.

```goose
fn main() { print("Hello, Goose!"); }
```

```sh
goosew --check hello.goose
goosew hello.goose -O2 -o hello.wasm
```

The first command checks types and lifetimes. The second writes a Wasm module.
With Node installed, the native release and source checkout can also build and run it in one step.

```sh
goosew hello.goose -O2 --run --runner node
```

This prints `Hello, Goose!`. Compiling alone does not require Node.

## Choose a target

| Goal | Command | What you need |
| --- | --- | --- |
| Rebuild on save | `goosew hello.goose --watch -O0 -o hello.wasm` | Keep the process running while you edit |
| Run in a browser | `goosew hello.goose --stdlib stdlib-web -O2 -o hello.wasm` | [Web host](host/web/README.md) and an HTTP server |
| Build a standalone Linux executable | `goosew hello.goose --target aot-x64 -O2 -o hello` | `wtime-aot` on your path. Use `aot-aarch64` for ARM64 |
| Compile and run through C | `goosew hello.goose --target c -O2 --run` | A native C compiler |
| Embed exported functions in C | `goosew add.goose --header add.h --standalone -O2 -o add.c` | [Example with add.goose and a C host](docs/WASM_EXAMPLES.md#call-the-same-function-from-c) |

Use `--daemon` for repeated command-line builds on Linux. For larger programs, see [parallel compilation, caching and memory64](docs/GUIDE.md). Run `goosew guide --cheatsheet` for a language reference.

### Browser and worker support

Serve `hello.wasm` and `host/web/` from the same origin. In a JavaScript module, load the program with the bundled host.

```js
import { runGoose } from "./host/web/index.js";

const result = await runGoose("./hello.wasm");
console.log(result.stdout);
```

Each Goose worker has its own Wasm instance and private linear memory. Workers communicate through typed queues. The host chooses how many threads to run, so you can change the thread count without recompiling. [Try a worker example or call JavaScript from Goose](docs/WASM_EXAMPLES.md).

## Benchmarks

In [60 paired builds of the Linux releases](bench/results/2026-12-17/snapshot-97/README.md), v2026.6-8 beat v2026.6-7 in every round. Median time saved within pairs was **29.00%** on EPYC and **16.58%** on Xeon. The new release used about 142 MiB more peak memory on each guest. A separate [source build](bench/results/2026-12-17/snapshot-97/README.md#source-builds) reached 1,033× on an EPYC 9V74, 801× on an EPYC 9V45 and 921× on a Ryzen 7 7800X3D. Each ratio compares 12 or 30 direct builds with one upstream build on the same host.

The [compiler memory comparison](bench/results/2026-12-17/compiler-pages/README.md) used the same atomic-counter profile in both builds. Requesting transparent huge pages saved **8.79% and 7.71%** within the two sets of matched Ryzen rounds, at a cost of **90 MiB** more peak memory. Four hosted guests saved 16.17–31.80% and used about 140 MiB more. Fresh upstream comparisons on two of those guests both reached 826×. Set `GOOSEW_HUGE_PAGES=0` to opt out.

The [earlier comparison of profile training on Snapshot 95](bench/results/2026-12-17/atomic-training/README.md) measured **3.11% less time** on Ryzen with automatic parallelism. Separate four-vCPU runs saved 3.31% on EPYC and 2.51% on Xeon. The [earlier release comparison](bench/results/2026-12-17/direct-wasm64/README.md) measured 299.9 ms for Snapshot 95 across eight different rounds on Ryzen.

### Building the compiler across targets

The [Snapshot 95 release measurements](bench/results/2026-12-17/v2026.6-6/README.md#building-the-compiler) used the same compiler sources under heavier load. Direct Wasm64 took **0.344 s** with 6.7 other logical CPUs busy. The two Clang paths reused the runtime. The x64 build via wtime-aot varied with background load.

![Building goosew at -O2 took 0.34 s for Direct Wasm64, 1.03 s via wtime-aot, 10.07 s via goosew and Clang, and 260.51 s via upstream Goose and Clang in a separate run](bench/charts/selfhost_speed.svg)

### Checking large inputs

On a [769-file import graph](bench/results/2026-12-17/v2026.6-6/README.md#checking-large-inputs), `goosew --check` went from **417 ms** in Snapshot 94 to **21 ms** in Snapshot 95. Checking 2,000 warnings after a long comment went from **238 ms** to **3.58 ms** with identical diagnostics. The chart compares instruction counts on four deliberately demanding inputs.

![Fewer instructions for warning-heavy files, large matches, record literals and many imports](bench/charts/release_checks.svg)

### Portable compiler reference

In the December 14 Snapshot 93 comparison, profiled native `goosew` rebuilt the full compiler as Wasm64 in **0.271 s** with `--jobs auto` (**0.280 s** with eight jobs, **0.437 s** single-threaded). On the **4.79 MB** `--slim` portable Wasm64 compiler (`--pipeline --outline --bundled-host --worker-arrays --slim`), a cold full rebuild took **0.493 s** on FastCompile with `--jobs auto` (`0.532 s` with three jobs), **0.626 s** on regular `wtime-aot`, **0.814 s** on V8, and **0.421 s** with cached `wtime-aot` machine code. All [80 reference builds](bench/results/2026-12-14/v2026.6-4/README.md#reference-runs-80-fresh-builds-8-rounds--10-modes) compiled the full frozen source tree at `-O2` and wrote identical bytes.

![Full Wasm64 builds with native goosew, V8 and wtime-aot, including a 0.421 s cached run and 0.493 s cold FastCompile run](bench/charts/self_compile.svg)

Bars show medians and black lines span eight runs. Only the cached run reuses engine machine code. Every process still reads and checks the full source tree.

The [December 16 concurrency experiments](bench/results/2026-12-16/throughput/README.md) measured split Clang builds on a heavily loaded host. With the runtime cached, independent workers reduced the median `-O2` self-build from **65.67 s to 45.35 s** across four pairs. An experimental [profile-guided Wasm64 build](selfhost/README.md#profile-guided-wasm64-data-regions) also rebuilt the compiler in Node with a **1 GiB** linear memory limit.

### Higher-concurrency scaling

`goosew` uses two independent native thread pools (`g_cpools[2]`), scales `--jobs auto` up to 16 logical CPUs, defers validation into the speculative overlap worker without copying immutable source/token buffers (`-32 to -50 MiB` peak RSS), and overlaps lifetime checks with optimization and emission for Direct Wasm, `--target c`, `aot-x64`, and `aot-aarch64`. On the portable Wasm64 compiler, up to four work-stealing streaming workers finish function bodies behind lifetime checks (`worker_join = 0.0 ms` on FastCompile `--jobs auto`).

![Matched PGO higher-concurrency self-build scaling across Wasm64, C codegen, aot-x64, and portable Wasm64](bench/charts/concurrency_scaling.svg)

In matched Clang-23 PGO comparisons from December 14 ([`higher-concurrency`](bench/results/2026-12-14/higher-concurrency/README.md)), `--target c` sped up **1.17×–1.24×** (`431.5 → 348.2 ms` at `j=4`, `442.5 → 372.5 ms` at `auto`), `aot-x64` sped up **1.27×–1.30×** at `auto` (`814.9 → 642.8 ms`), `wasm-direct` cut **32–50 MiB** RSS while speeding up **1.05×–1.16×**, and cached portable `wtime-aot` sped up **1.16×** at `auto` (`679.2 → 584.8 ms`). Resident `--daemon` sessions also support `-O2` rebuilds (`94.2 ms` warm body edit / `1.93 ms` unchanged repeat; [`next-wave`](bench/results/2026-12-14/next-wave/README.md)).

### Cold startup on wtime-aot

The portable compiler checks array lifetimes while up to four streaming workers optimize and generate Wasm. With `--jobs auto` on FastCompile, the [eight cold reference rebuilds](bench/results/2026-12-14/v2026.6-4/README.md#reference-runs-80-fresh-builds-8-rounds--10-modes) took **0.493 s** at the median (`0.532 s` with three jobs). Lifetime checks took **238 ms**, worker launch took **9.6 ms**, engine translation took **78 ms**, and the parent waited **0.0 ms** on worker join.

The chart splits engine translation from the rest of the comparison above. The [optional compiler](selfhost/wasm-jobs/README.md#smaller-compiler-modules) can fan out function finalization across up to four streaming workers while the main thread checks lifetimes. [FastCompile](host/wtime-aot/README.md#experimental-cold-runner) remains optional because it can slow down compute-heavy programs.

![Cold rebuild time split between engine translation and the rest of the build](bench/charts/aot_time.svg)

### Building small programs

Across eight examples at `-O2`, the median was **5.28 ms** for a Wasm module and **13.75 ms** for a Linux x64 executable via wtime-aot. With the runtime cached, `goosew` and Clang took **165.51 ms** and upstream Goose v2026.6 and Clang took **90.12 ms**.

![Median build times for Direct Wasm, wtime-aot x64 and the two Clang toolchains](bench/charts/build_comparison.svg)

An unchanged Clang rebuild with all objects cached took **26.79 ms**, including linking. The eight direct Wasm files totaled **215,910 bytes**, down 1,595 bytes from Snapshot 94. [Cache results and per-program builds](bench/RESULTS.md#native-c)

![Build times for eight examples as Wasm modules and standalone x64 executables](bench/charts/everyday_dev_loop.svg)

All 16 logical CPUs were available on a Ryzen 7 7800X3D running Linux. [December 17 measurements and output checks](bench/results/2026-12-17/v2026.6-6/README.md#eight-example-programs)

[**All performance charts**](bench/RESULTS.md) · [Program runtime](bench/RESULTS.md#program-runtime) · [V8 and wtime](bench/RESULTS.md#portable-compiler) · [Large projects](bench/RESULTS.md#large-projects) · [Thread scaling](bench/RESULTS.md#thread-scaling) · [Archive](bench/ARCHIVE.md)

## Compatibility

`goosew` tracks [upstream Goose v2026.6](docs/FEATURES.md), including coroutines, linear handles, trusted functions and compile-time assertions. The name lets you keep upstream `goose` installed alongside it. `goosew fmt` and `goosew lsp` call upstream `goose` on your path or the executable specified by `GOOSE_UPSTREAM`.

[Release v2026.6-8](selfhost/results/2026-12-17/snapshot-97/README.md) passed all 3,961 upstream test rows and all 6,940 split-native rows. The wider suite has two known [Wasm32 failures](tests/conformance/known-gaps.json) and six [memory64 failures](tests/conformance/known-gaps-memory64.json) across three capacity tests.

## Documentation

- [Command line and project files](docs/GUIDE.md) · [Language support](docs/FEATURES.md) · [Wasm target and host ABI](docs/TARGET.md)
- [Web host](host/web/README.md) · [Browser standard library](stdlib-web/README.md) · [Wasmtime](host/rust/README.md) · [wtime-aot](host/wtime-aot/README.md) · [wtime interpreter](host/wtime/README.md)
- [Compiler and bootstrap](selfhost/README.md) · [Testing](tests/README.md) · [Benchmark methods](bench/README.md)
- [Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [License](LICENSE)
