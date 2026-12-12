# Goose to Wasm

`goosew` compiles [Goose](https://github.com/aardappel/goose) directly to WebAssembly. Write a program once, run it in a browser or on the command line, and build a native executable or a C library from the same source. The compiler itself is written in Goose.

**[Try the browser demos](https://mewhhaha.github.io/goose-to-wasm/)** · [Download v2026.6-2](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-2) · [CLI guide](docs/GUIDE.md) · [Examples](examples/README.md) · [Benchmarks](#benchmarks)

![Building goosew at -O2 took 0.98 s for Direct Wasm64 (427×), 1.76 s for native x64 via wtime-aot (238×) and 418.24 s with upstream Goose and Clang (1×)](bench/charts/selfhost_speed.svg)

For this self-build, `goosew` produced a native Linux x64 executable through the wtime-aot v0.12.0 CLI **238× faster** than upstream Goose v2026.6 with Clang. Stopping at a portable Wasm64 module gave a **427× speedup** over the same baseline. [Measurements and output checks](bench/results/2026-12-12/selfhost-speed/README.md) cover five builds per `goosew` target and one upstream run under similar CPU load.

## Install

Download the [release archive](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-2) for Linux x64, macOS Apple silicon or Intel, or Windows x64. Keep the extracted directory together. It contains the compiler, standard libraries and JavaScript host. Building Wasm requires only `goosew`.

On Linux, run these commands from your downloads directory. On macOS, replace `linux-x64` in both commands with `macos-arm64` or `macos-x64`.

```sh
tar -xzf goose-to-wasm-v2026.6-2-linux-x64.tar.gz
cd goose-to-wasm-v2026.6-2-linux-x64
export PATH="$PWD/bin:$PATH"
goosew --version
```

<details>
<summary>Windows PowerShell</summary>

```powershell
Expand-Archive goose-to-wasm-v2026.6-2-windows-x64.zip -DestinationPath .
Set-Location goose-to-wasm-v2026.6-2-windows-x64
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

The [portable Wasm64 bundle](https://github.com/mewhhaha/goose-to-wasm/releases/download/v2026.6-2/goose-to-wasm-v2026.6-2-wasm.tar.gz) lets you run the compiler itself in a Wasm engine. From the extracted bundle, with a memory64-capable Node installation, run `node scripts/run_wasm.mjs bin/goosew.wasm -- --version`.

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

The first command checks types and lifetimes. The second writes a Wasm module. To run it with Node (tested with Node 26), save this as `run.mjs` next to `hello.wasm`.

```js
import { readFile } from "node:fs/promises";
import { runGoose } from "./host/web/index.js";

const result = await runGoose(await readFile("hello.wasm"));
process.stdout.write(result.stdout);
```

Run `node run.mjs` to print `Hello, Goose!`. From a source checkout you can also build and run in one command with `goosew hello.goose -O2 --run --runner node`.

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

### Rebuilding the compiler

Native `goosew` rebuilt the compiler as Wasm64 in **0.692 s** with eight jobs. The portable compiler used three jobs and took **1.528 s** on the experimental FastCompile runner, **1.884 s** on regular wtime-aot and **2.014 s** on V8. All [56 builds](bench/results/2026-12-12/shrink-checks/README.md#reference-runs) compiled the full source tree at `-O2` and wrote identical bytes.

![Full Wasm64 builds with native goosew, V8 and wtime-aot, including a 1.172 s prepared run](bench/charts/self_compile.svg)

Bars show medians and black lines span eight runs. Only the cached bar reuses engine machine code. Background work varied from one run to the next. The [earlier 0.565 s native result](bench/results/2026-12-12/self-compile/README.md) used different sources and a quieter machine.

For a **native Linux x64 executable**, the [optional Goose worker](selfhost/aot-jobs/README.md) starts generating code while the main thread checks lifetimes. With eight jobs and the same wtime revision, the median fell from **1.193 s to 0.937 s**. The worker finished sooner in [all eight matched pairs](bench/results/2026-12-12/cold-tiers/README.md#linux-x64-output). Every build produced the same executable.

For smaller programs the optional compiler can skip worker startup and keep all eight jobs available for individual stages. With explicit `--jobs 8`, [four examples took 18–24% less time](bench/results/2026-12-12/aot-selection/README.md) than with the previous worker policy. The compiler self-build still uses the worker.

### Cold startup on wtime-aot

In [eight paired trials](bench/results/2026-12-12/shrink-checks/README.md), the portable compiler's median rebuild time fell from **1.576 s to 1.477 s**. It skips redundant checks on references and uses a faster copy for disjoint memory ranges. Each process translated the compiler from Wasm before reading the sources.

The chart splits engine translation from the rest of each build in the 56-build comparison above. The [third job](selfhost/wasm-jobs/README.md#parallel-body-finalization) finishes functions during emission. It helps when emission holds up the build. Background work used about 4.5 logical CPUs in both FastCompile configurations. [FastCompile](host/wtime-aot/README.md#experimental-cold-runner) remains optional because compute-heavy programs can run slower.

![Cold rebuild time split between engine translation and the rest of the build](bench/charts/aot_time.svg)

### Building small programs

Across eight examples at `-O2`, the median was **5.22 ms** for a Wasm module and **13.45 ms** for a standalone Linux x64 executable through wtime-aot. Both Clang paths produce Linux executables. Upstream refers to Goose v2026.6.

![Median build times for Direct Wasm, wtime-aot x64 and the two Clang toolchains](bench/charts/build_comparison.svg)

Here’s how much time each example took with the two fastest targets. The [per-program Clang comparison](bench/RESULTS.md#native-c) uses a separate scale.

![Build times for eight examples as Wasm modules and standalone x64 executables](bench/charts/everyday_dev_loop.svg)

These benchmarks used an unprofiled compiler on a Ryzen 7 7800X3D running Linux. [Raw timings, load and output checks](bench/results/2026-12-12/self-compile/README.md)

[**All performance charts**](bench/RESULTS.md) · [Program runtime](bench/RESULTS.md#program-runtime) · [V8 and wtime](bench/RESULTS.md#portable-compiler) · [Large projects](bench/RESULTS.md#large-projects) · [Thread scaling](bench/RESULTS.md#thread-scaling) · [Archive](bench/ARCHIVE.md)

## Compatibility

`goosew` tracks [upstream Goose v2026.6](docs/FEATURES.md), including coroutines, linear handles, trusted functions and compile-time assertions. The name lets you keep upstream `goose` installed alongside it. `goosew fmt` and `goosew lsp` call upstream `goose` on your path or the executable specified by `GOOSE_UPSTREAM`.

[Release v2026.6-2](selfhost/results/2026-12-08/snapshot-91/README.md) passed all 3,961 upstream test rows and all 6,940 split-native rows. The wider suite has two known [Wasm32 failures](tests/conformance/known-gaps.json) and six [memory64 failures](tests/conformance/known-gaps-memory64.json) across three capacity tests.

## Documentation

- [Command line and project files](docs/GUIDE.md) · [Language support](docs/FEATURES.md) · [Wasm target and host ABI](docs/TARGET.md)
- [Web host](host/web/README.md) · [Browser standard library](stdlib-web/README.md) · [Wasmtime](host/rust/README.md) · [wtime-aot](host/wtime-aot/README.md) · [wtime interpreter](host/wtime/README.md)
- [Compiler and bootstrap](selfhost/README.md) · [Testing](tests/README.md) · [Benchmark methods](bench/README.md)
- [Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [License](LICENSE)
