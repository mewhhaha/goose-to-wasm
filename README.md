# Goose to Wasm

**`goosew` is a faster compiler for [Goose](https://github.com/aardappel/goose).** It compiles directly to WebAssembly for the browser or command line. For native executables, use wtime-aot or a C compiler.

Wasm comes from [gosling](gosling/README.md), a compiler of about 11,000 lines that goes from the text of a function straight to its instructions, or to C. `--compiler classic` chooses the older compiler.

[Upstream Goose defines the language](docs/FEATURES.md). Our release titles name the version we follow. For example, [goosew v2026.6-41 for Goose v2026.6](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-41) is our forty-first release targeting Goose v2026.6.

**[Try the browser demos](https://mewhhaha.github.io/goose-to-wasm/)** · [Download v2026.6-41](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-41) · [CLI guide](docs/GUIDE.md) · [Examples](examples/README.md) · [Install](#install) · [Benchmarks](#benchmarks)

Direct Wasm grows [Goose data stacks](#how-goose-data-stacks-work-in-wasm) on demand without a memory profile. Use `--wasm-sparse-stacks` for native Wasm64 hosts with ample virtual address space. [Choosing Wasm data stacks](docs/GUIDE.md#choosing-wasm-data-stacks) · [Self-check results](bench/results/2026-12-21/stack-defaults/README.md)

## Benchmarks

<!-- Written by bench/readme_charts.py -->
**Our benchmark is the compiler itself.** `goosew` is written in Goose, and this version of it spans [82,100 lines across 27 files](bench/results/2027-01-02/v2026.6-40-wtime-v0.18.64/README.md). We built the same source four ways at `-O2` on six GitHub Actions Linux runners with four vCPUs each, with the published builds of [`goosew v2026.6-40`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-40) and [`wtime-aot v0.18.64`](https://github.com/mewhhaha/wtime/releases/tag/v0.18.64).

![Time to compile goosew on Xeon 6973P-C and EPYC 7763. Direct Wasm took 173 and 269 ms, wtime-aot 369 and 578 ms, goosew with Clang 48.4 and 71.2 s and upstream Goose 345 and 504 s.](bench/charts/self_build_release.svg)

- **Direct Wasm** made a portable Wasm64 module (3.68 MB) in 173 to 270 ms. That is **1,849 to 1,992 times faster** than upstream Goose built a native executable on the same machine. How many times depends mostly on the runner's processor.
- **Native x64 through `wtime-aot`** (5.78 MB) took 369 to 581 ms, **860 to 936 times faster** than upstream.
- **Native x64 through Clang** took 48 to 72 s, 7 times faster than upstream.

Each compiler that we built this way made the same Wasm module from the same source. [Measurements of all six runners](bench/results/2027-01-02/v2026.6-40-wtime-v0.18.64/README.md)

### Compared with earlier releases

GitHub gives each run other machines, so times from different runs can't be compared. Each runner therefore builds the same source with earlier releases too. Compared with `v2026.6-18`, `v2026.6-40` takes 33% less time with four jobs and 15% less time with one, the median of the six runners.

![Time to compile goosew by release, v2026.6-18 as 100. v2026.6-18, v2026.6-37, v2026.6-38, v2026.6-39 and v2026.6-40 took 100, 121, 82, 84, 85 with one job and 100, 100, 66, 67, 67 with four.](bench/charts/self_build_releases.svg)

### More threads

This large program compiles 1.7 to 1.9 times as fast with `--jobs 4` as with `--jobs 1`. The runners' four vCPUs are two processor cores with two threads each. Four separate builds at the same time get only 2.6 times as much done there as one build alone, so that is about the most that `--jobs 4` can reach. The default, `--jobs auto`, uses all vCPUs.

![Speedup of compiling goosew with one to four jobs on Xeon 6973P-C and EPYC 7763. With four jobs 1.85 and 1.70 times as fast as with one.](bench/charts/self_build_scaling.svg)

### Small programs

Across eight examples at `-O2`, the median Wasm module took **5.5 ms** and the median Linux x64 executable through `wtime-aot` **11.3 ms**, each in a new process. Clang took 250 ms for the C of `goosew`, and 131 ms for that of upstream Goose, which keeps its compiled runtime for the next build.

![Median build time of eight programs. Direct Wasm 5.5 ms, wtime-aot 11.3 ms, goosew with Clang 250 ms and upstream Goose with Clang 131 ms.](bench/charts/build_comparison.svg)

![Build times of the eight examples as Wasm modules and as Linux x64 executables](bench/charts/everyday_dev_loop.svg)
<!-- End of the written part -->

[All performance charts](bench/RESULTS.md) · [Program runtime](bench/RESULTS.md#program-runtime) · [Profile a compiler build](bench/COMPILE_LAB.md) · [V8 and wtime](bench/RESULTS.md#portable-compiler) · [Large projects](bench/RESULTS.md#large-projects) · [Thread scaling](bench/RESULTS.md#thread-scaling) · [Archive](bench/ARCHIVE.md)

## Install

Download the [release archive](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-41) for Linux x64, macOS Apple silicon or Intel, or Windows x64. Keep the extracted directory together. It contains the compiler, standard libraries and JavaScript host. Building Wasm requires only `goosew`.

On Linux, run these commands from your downloads directory. On macOS, replace `linux-x64` in both commands with `macos-arm64` or `macos-x64`.

```sh
tar -xzf goose-to-wasm-v2026.6-41-linux-x64.tar.gz
cd goose-to-wasm-v2026.6-41-linux-x64
export PATH="$PWD/bin:$PATH"
goosew --version
```

<details>
<summary>Windows PowerShell</summary>

```powershell
Expand-Archive goose-to-wasm-v2026.6-41-windows-x64.zip -DestinationPath .
Set-Location goose-to-wasm-v2026.6-41-windows-x64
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

The [portable Wasm64 bundle](https://github.com/mewhhaha/goose-to-wasm/releases/download/v2026.6-41/goose-to-wasm-v2026.6-41-wasm.tar.gz) lets you run the compiler itself in a Wasm engine. From the extracted bundle, with a memory64-capable Node installation, run `node scripts/run_wasm.mjs bin/goosew.wasm -- --version`.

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

Use `--watch` to build again whenever a file changes. For larger programs, see [parallel compilation, caching and memory64](docs/GUIDE.md). Run `goosew guide --cheatsheet` for a language reference.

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

[Release v2026.6-41](selfhost/results/2027-01-02/snapshot-130/README.md) fixes wrong results that v2026.6-38 to v2026.6-40 give with functions that give back several arrays and with deep recursion in 32-bit modules, and gives errors for many wrong programs that those releases took. [Release v2026.6-40](selfhost/results/2027-01-02/snapshot-129/README.md) fixes a rare invalid module that v2026.6-38 and v2026.6-39 can make with several jobs, and four smaller faults of theirs. [Release v2026.6-39](selfhost/results/2027-01-01/snapshot-128/README.md) fixes comparisons of structs with slices, which v2026.6-38 could get wrong, and makes C and native programs with [gosling](gosling/README.md) too. [Release v2026.6-38](selfhost/results/2027-01-01/snapshot-127/README.md) makes Wasm with gosling, a new compiler that takes a fraction of the time. [Release v2026.6-37](selfhost/results/2027-01-01/snapshot-126/README.md) copies arrays of bytes, numbers and plain structs whole when native threads exchange messages. [Release v2026.6-36](selfhost/results/2027-01-01/snapshot-125/README.md) compiles some very large programs nearly ten times faster with several jobs and refuses an index whose function shortens the array it indexes. [Release v2026.6-35](selfhost/results/2026-12-27/snapshot-124/README.md) fixes embedded files that v2026.6-31 to v2026.6-34 could mix up with more than one job. [Release v2026.6-34](selfhost/results/2026-12-27/snapshot-123/README.md) compiles large programs faster, goose-surf's native host in 37% less time with four jobs, and refuses some programs with dangling references that earlier releases accepted. [Release v2026.6-33](selfhost/results/2026-12-27/snapshot-122/README.md) compiles programs with large texts faster on several cores. [Release v2026.6-32](selfhost/results/2026-12-26/snapshot-121/README.md) writes shorter code for arrays: P-256 in goose-crypto takes 26 to 29% less time. [Release v2026.6-31](selfhost/results/2026-12-26/snapshot-120/README.md) checks the types of functions on several threads. [Release v2026.6-30](selfhost/results/2026-12-26/snapshot-119/README.md) optimizes functions on several threads and fixes nested functions that are passed to other functions, which could give invalid Wasm at `-O2`. [Release v2026.6-29](selfhost/results/2026-12-25/snapshot-118/README.md) takes a quarter off compiling scriptw, because it generates programs that use `json.parse` once instead of twice. Releases [v2026.6-28](selfhost/results/2026-12-25/snapshot-117/README.md) and [v2026.6-27](selfhost/results/2026-12-25/snapshot-116/README.md) shorten large compiles: with four jobs, goose-surf's native host takes 60% less time than with v2026.6-26, and `goosew` itself 33% less. Release v2026.6-26 cut the time of small encryption messages in goose-crypto by 22 to 35%, and v2026.6-25 fixed loops that could skip bounds checks at `-O2`. Use them with `wtime-aot` v0.18.59 or later, except v0.18.60, which stops with an error on some valid programs. One Goose program can use sockets and shared memory on [Linux](host/linux/README.md) and [macOS](host/macos/README.md) through hosts written in Goose. Since v2026.6-19, pooled Wasm data stacks share one memory by default, and the examples' Wasm is about 2.5× smaller than in v2026.6-18 by geometric mean. The [specification map](docs/SPEC_COVERAGE.md) links all 600 rule groups to direct tests. Both Wasm failure lists are empty.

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
