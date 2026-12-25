# Goose to Wasm

**`goosew` is a faster compiler for [Goose](https://github.com/aardappel/goose).** It compiles directly to WebAssembly for the browser or command line. For native executables, use wtime-aot or a C compiler.

[Upstream Goose defines the language](docs/FEATURES.md). Our release titles name the version we follow. For example, [goosew v2026.6-27 for Goose v2026.6](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-27) is our twenty-seventh release targeting Goose v2026.6.

**[Try the browser demos](https://mewhhaha.github.io/goose-to-wasm/)** · [Download v2026.6-27](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-27) · [CLI guide](docs/GUIDE.md) · [Examples](examples/README.md) · [Install](#install) · [Benchmarks](#benchmarks)

Direct Wasm grows [Goose data stacks](#how-goose-data-stacks-work-in-wasm) on demand without a memory profile. Use `--wasm-sparse-stacks` for native Wasm64 hosts with ample virtual address space. [Choosing Wasm data stacks](docs/GUIDE.md#choosing-wasm-data-stacks) · [Self-check results](bench/results/2026-12-21/stack-defaults/README.md)

## Benchmarks

**Our benchmark is the compiler itself.** `goosew` is written in Goose and spans [82,100 lines across 27 files](bench/results/2026-12-23/v2026.6-18-wtime-0.18.38/README.md). We built the same source four ways at `-O2` on GitHub Actions Linux runners with four vCPUs each.

![Time to compile goosew on Xeon 6975P-C and EPYC 9V45. Direct Wasm took 303.1 and 238.7 ms, wtime-aot took 681.8 and 554.0 ms, goosew with Clang took 31.11 and 26.57 s, and upstream Goose took 354.64 and 259.66 s.](bench/charts/self_build_release.svg)

With the published PGO Linux release of [`v2026.6-18`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-18), Direct Wasm built a portable Wasm64 module (`8.60 MB`) **1,170× faster on Xeon 6975P-C** (`303.1 ms`; **1,214–1,302×** / `333.8–363.1 ms` on Xeon 8573C) and **1,088× faster on EPYC 9V45** (`238.7 ms`; **1,453×** / `260.8 ms` on EPYC 9V74 and **1,703×** / `311.1 ms` on EPYC 7763) than upstream Goose built a native executable — while single-core `--jobs 1` Direct Wasm took `378.4–569.9 ms` (**686–1,092×**). For native Linux x64 output, `goosew` with standalone [`wtime-aot v0.18.38`](https://github.com/mewhhaha/wtime/releases/tag/v0.18.38) (`14.06 MB`) compiled in under a second on every tested runner — **520× faster on Xeon 6975P-C** (`681.8 ms`), **469× faster on EPYC 9V45** (`554.0 ms`), **536× faster on EPYC 9V74** (`707.6 ms`), **552× faster on EPYC 7763** (`960.3 ms`), and **478–489× faster on Xeon 8573C** (`888.7–921.9 ms`) — while `goosew` with Clang was **9.8–11.4× faster** (`26.57–53.05 s`).

We timed 12 builds each for Direct Wasm (`--jobs auto` and `--jobs 1`) and wtime-aot and three for `goosew` with Clang. Each median is compared with one upstream Goose build on the same runner. The resulting compilers all reproduced the same reference Wasm module.

[Measurements and reproduction steps](bench/results/2026-12-23/v2026.6-18-wtime-0.18.38/README.md) · [Previous `v2026.6-18` + `wtime-aot v0.18.36` run](bench/results/2026-12-23/v2026.6-18-wtime-0.18.36/README.md) · [All performance charts](bench/RESULTS.md) · [Program runtime](bench/RESULTS.md#program-runtime)

<details>
<summary><strong>More benchmarks</strong> · earlier releases, large inputs, portable builds and examples</summary>

### Release comparisons

The [v2026.6-9 source build](bench/results/2026-12-17/shrink-qualification/README.md#snapshot-98-source-build) used 0.79% fewer instructions than v2026.6-8 on Ryzen. In 320 low-contention pairs on four Xeon runners, CPU time fell 0.21–0.56%. Elapsed time was effectively unchanged.

The [v2026.6-8 Linux download](bench/results/2026-12-17/snapshot-97/README.md#published-linux-builds) produced portable Wasm64 in **460.33 ms** at the median on a four-vCPU EPYC 7763. [Upstream Goose v2026.6 and Clang](bench/results/2026-12-17/snapshot-97/archive-2-upstream.json) built a Linux executable from the same source in **516.66 seconds**. The median speedup was **1,122×**. The same download reached **827×** on a Xeon 6973P-C.

![Direct Wasm64 self-build speed relative to upstream on five hosts, from 801× to 1,122×](bench/charts/direct_release.svg)

Each row compares 12 or 30 direct builds with one upstream build on the same host. These ratios measure **compilation time**.

In [60 paired builds of the Linux releases](bench/results/2026-12-17/snapshot-97/README.md), v2026.6-8 beat v2026.6-7 in every round. Median time saved within pairs was **29.00%** on EPYC and **16.58%** on Xeon. Peak memory grew by about 142 MiB on each guest. The [Linux memory comparison](bench/results/2026-12-17/compiler-pages/README.md) explains the tradeoff and the `GOOSEW_HUGE_PAGES=0` option.

### Building the compiler across targets

The [low-contention Ryzen run](bench/results/2026-12-17/snapshot-97/README.md#source-builds) took **274.86 ms** for Direct Wasm64 versus **253.04 s** for upstream, or **921×**. In the [separate cross-target run](bench/results/2026-12-17/v2026.6-8/README.md#building-the-compiler), about 14 of 16 logical CPUs were busy with other work during direct builds. The chart reports elapsed time under that load. The Clang build reused the runtime.

![Under heavy load, Direct Wasm64 took 0.622 s, native x64 via wtime-aot 1.988 s and goosew with Clang 13.673 s](bench/charts/selfhost_speed.svg)

### Checking large inputs

[Snapshots 96 and 97](bench/results/2026-12-17/v2026.6-8/README.md#checking-large-inputs) returned identical diagnostics. Instruction counts rose by less than 0.4% on each case. Snapshot 97 checked the 769-file import graph in **22.66 ms** and reported 2,000 warnings in **3.53 ms**.

![Median user-mode instructions for warnings, match arms, record fields and imports](bench/charts/release_checks.svg)

### Portable compiler and parallel builds

In a [separate loaded run](bench/results/2026-12-17/v2026.6-8/README.md#portable-compiler), the native compiler and the [experimental parallel Wasm64 compiler](selfhost/wasm-jobs/README.md) produced identical bytes in all 49 builds. Only the cached row reuses engine machine code. The downloadable Wasm compiler exhausted a data region on this full self-build.

![Native compiler at one, four and automatic jobs alongside experimental portable builds on wtime-aot and V8](bench/charts/portable_release.svg)

### Building small programs

Across [eight examples](bench/results/2026-12-17/v2026.6-8/README.md#eight-example-programs) at `-O2`, producing a Wasm module took **7.00 ms** and building a Linux x64 executable via wtime-aot took **17.22 ms**. With the runtime cached, `goosew` and Clang took **203.60 ms** and upstream Goose and Clang took **122.76 ms**.

![Median build times for Direct Wasm, wtime-aot x64 and the two Clang toolchains](bench/charts/build_comparison.svg)

The eight Wasm files totaled **215,910 bytes**, identical to Snapshot 96. A separate [cache benchmark](bench/RESULTS.md#native-c) measured **68.16 ms** for an unchanged Clang rebuild including linking.

![Build times for eight examples as Wasm modules and standalone x64 executables](bench/charts/everyday_dev_loop.svg)

</details>

[Profile a compiler build](bench/COMPILE_LAB.md) · [V8 and wtime](bench/RESULTS.md#portable-compiler) · [Large projects](bench/RESULTS.md#large-projects) · [Thread scaling](bench/RESULTS.md#thread-scaling) · [Archive](bench/ARCHIVE.md)

## Install

Download the [release archive](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-27) for Linux x64, macOS Apple silicon or Intel, or Windows x64. Keep the extracted directory together. It contains the compiler, standard libraries and JavaScript host. Building Wasm requires only `goosew`.

On Linux, run these commands from your downloads directory. On macOS, replace `linux-x64` in both commands with `macos-arm64` or `macos-x64`.

```sh
tar -xzf goose-to-wasm-v2026.6-27-linux-x64.tar.gz
cd goose-to-wasm-v2026.6-27-linux-x64
export PATH="$PWD/bin:$PATH"
goosew --version
```

<details>
<summary>Windows PowerShell</summary>

```powershell
Expand-Archive goose-to-wasm-v2026.6-27-windows-x64.zip -DestinationPath .
Set-Location goose-to-wasm-v2026.6-27-windows-x64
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

The [portable Wasm64 bundle](https://github.com/mewhhaha/goose-to-wasm/releases/download/v2026.6-27/goose-to-wasm-v2026.6-27-wasm.tar.gz) lets you run the compiler itself in a Wasm engine. From the extracted bundle, with a memory64-capable Node installation, run `node scripts/run_wasm.mjs bin/goosew.wasm -- --version`.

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

## Compatibility

`goosew` tracks [upstream Goose v2026.6](docs/FEATURES.md), including coroutines, linear handles, trusted functions and compile-time assertions. The name lets you keep upstream `goose` installed alongside it. `goosew fmt` and `goosew lsp` call upstream `goose` on your path or the executable specified by `GOOSE_UPSTREAM`.

[Release v2026.6-27](selfhost/results/2026-12-25/snapshot-116/README.md) shortens large compiles: goose-surf's native host takes half the time and `goosew` itself 37% less with four jobs. Release v2026.6-26 cut the time of small encryption messages in goose-crypto by 22 to 35%, and v2026.6-25 fixed loops that could skip bounds checks at `-O2`. Use them with `wtime-aot` v0.18.53 or later. One Goose program can use sockets and shared memory on [Linux](host/linux/README.md) and [macOS](host/macos/README.md) through hosts written in Goose. Since v2026.6-19, pooled Wasm data stacks share one memory by default, and the examples' Wasm is about 2.5× smaller than in v2026.6-18 by geometric mean. The [specification map](docs/SPEC_COVERAGE.md) links all 600 rule groups to direct tests. Both Wasm failure lists are empty.

## How Goose data stacks work in Wasm

Goose stores variable-sized data on **data stacks** separate from the call stack. Each live resizable array sits at the top of its own data stack, so appending advances that stack's top without moving earlier elements. When the owning scope ends, another value can reuse the space.

Here `data` grows to 10 MiB while `tags` stays at one byte. The reference `first` still points to the original element after all those pushes.

```goose
fn main() {
    var data: u8[>..] = [7];
    let first = &data[0];
    var tags: u8[>..] = [1];
    for i in 1..(10 * 1024 * 1024) { data.push(0); }
    first = 42;
    assert(data[0] == 42 && tags[0] == 1);
}
```

### Why we moved away from fixed regions

Native Goose reserves a large virtual address range for each stack and gets physical pages as it uses them. Wasm's `memory.grow` can only add pages at the end of a linear memory. If `tags` sits just after `data`, growing that memory adds space after `tags`, where `data` can't use it.

Our original layout left room after each array by dividing memory into fixed regions up front. With the default 16 MiB budget, the example above fails with `data region exhausted` under `--wasm-fixed-regions`. The unused space in the region for `tags` can't help `data`. A profile can adjust the split for one workload, but another input may need a different split.

### Three ways to grow in place

`goosew` computes an upper bound on how many stacks can be live at once. All three layouts let the program grow them on demand without first profiling their sizes.

- [**Pooled in one memory**](#pooled-stacks-in-one-memory) is the default for direct Wasm and Wasm32 ahead-of-time (AOT) builds.
- [**Portable**](#portable-stacks) (`--portable`) uses a pool of memories. `goosew` also picks it when one memory can't give every stack enough room.
- [**Sparse**](#sparse-stacks) (`--wasm-sparse-stacks`) uses one large memory. Default for Wasm64 AOT builds.

### Pooled stacks in one memory

Call frames come first, and each stack in the pool gets its own range after them. A range is normally as long as the whole page budget, 16 MiB by default, so any one stack can use all of it. In the example, `data` fills 10 MiB of its range and `tags` uses the start of the next one.

An element's address is an ordinary offset, so a load or store is one plain Wasm instruction. The budget still counts only the space that stacks have grown into. Wasm memory itself has to reach the last range in use, so its reported size can be much larger than that. Engines that map memory on first touch leave the gaps out of RAM. Use `--portable` on engines that copy memory to grow it, or where a host limits the size of a memory.

### Portable stacks

`goosew` keeps call frames and array headers in memory 0. In our example, `data` and `tags` each get a separate memory from the pool for their elements. This lets `memory.grow` add pages to `data` alone.

![Portable layout after the loop. Memory 0 uses 16 pages, data uses 160 pages and tags uses one, for a total of 177 out of 256 pages.](docs/portable-stacks.svg)

Each address records which memory to use and the byte offset within it. As `data` grows from one page to 160, `first` keeps pointing to offset zero in the same memory. The single byte in `tags` costs one 64 KiB page. All three memories count toward the same 16 MiB budget.

When a stack goes out of scope, the pool can reuse its memory. If more stacks are live than the pool has memories, the last memory holds multiple stacks in separate slots.

### Sparse stacks

With 64-bit addresses, `goosew` can leave a large gap between the starts of two stacks. Each address is a byte offset into one Wasm memory. By default, `tags` starts 64 MiB after `data`, so the 10 MiB of pushes fit without moving either array.

![Sparse layout in one Wasm64 memory. Each stack has a 64 MiB range. Data occupies the first 10 MiB of its range and tags uses one byte at the start of the next.](docs/sparse-stacks.svg)

The first byte of `tags` makes Wasm memory grow far enough to reach the second range. On a host that allocates physical pages only when touched, the unused gap can stay out of RAM. The trade-off is a large virtual address range that can exceed a browser engine's limit.

For each stack, `goosew` tracks how far it can grow before checking memory again. For `data`, that boundary starts at 64 KiB, then advances to 256 KiB, 512 KiB and so on. Most pushes just advance the stack top. A 64 KiB guard at the end of each default range protects the next stack from overflow.

### How the Wasm layouts compare with native Goose

**Sparse Wasm64 comes closest to the native layout.** Both give each stack its own address range. Portable Wasm preserves the same behavior by letting separate memories grow independently.

| Property | Native Goose | Sparse Wasm64 | Pooled in one memory | Portable Wasm |
| --- | --- | --- | --- | --- |
| Address of an element | Native pointer | Byte offset in one memory | Byte offset in one memory | Memory ID and byte offset |
| How a stack grows | Page faults bring in pages on first access | Check the chunk boundary and grow memory if needed | Check the budget and grow memory if needed | Check available space and add pages to the selected memory |
| Default space | 2 GiB reserved per stack | 64 MiB per stack, including the guard | 16 MiB shared across all stacks | 16 MiB shared across all memories |

The first two sizes describe virtual address space. The pooled budgets count Wasm pages as the stacks grow. None of these figures measures physical RAM usage.

In every layout, the compiler plans stack lifetimes and storage becomes reusable when the owning scope ends. In the example, `data` grows independently of `tags` without Goose having to copy the array. Writing through `first` still updates `data[0]`.

See [Choosing Wasm data stacks](docs/GUIDE.md#choosing-wasm-data-stacks) for overrides and compatibility fallbacks, and [the compiler self-check](bench/results/2026-12-21/stack-defaults/README.md) for a comparison on a full Goose program.

## Documentation

- [Command line and project files](docs/GUIDE.md) · [Language support](docs/FEATURES.md) · [Wasm target and host ABI](docs/TARGET.md)
- [Web host](host/web/README.md) · [Browser standard library](stdlib-web/README.md) · [Wasmtime](host/rust/README.md) · [Linux host for wtime-aot](host/linux/README.md) · [macOS host for wtime-aot](host/macos/README.md) · [wtime (Goose Edition)](https://github.com/mewhhaha/wtime)
- [Compiler and bootstrap](selfhost/README.md) · [Testing](tests/README.md) · [Benchmark methods](bench/README.md)
- [Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md)

## License

Original Goose-to-Wasm code is available under the [MIT License](LICENSE).
The [Goose runtime](native/runtime/NOTICE), code derived from it and
[upstream examples](examples/README.md) retain their [Apache 2.0 license](native/runtime/LICENSE).
Third-party benchmarks retain their own licenses.
