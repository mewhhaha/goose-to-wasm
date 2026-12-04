# Goose to Wasm

**A fast, self-hosted [Goose](https://github.com/aardappel/goose) compiler built for rapid edit-compile-run development.**

Compile Goose directly to **WebAssembly in milliseconds** — with no C compiler in your dev loop — and compile the exact same code to **native binaries or C libraries** when you ship.

**[Latest release: `v2026.5-2`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.5-2)** (tracks upstream Goose `v2026.5`) · **[Play all 9 official Goose examples in your browser](https://mewhhaha.github.io/goose-to-wasm/)** (WebGL2 + Web Audio + JSPI) · **[Compatibility tracker](docs/FEATURES.md)**

![Median -O2 build time across eight Goose examples: 6.05 ms with goosew v2026.5-2 Direct Wasm vs 111.9 ms with upstream Goose v2026.5 native (18.5× faster).](bench/results/2026-12-04/v2026.5-benchmarks/readme_overview.svg)

<details><summary>Key metrics at a glance</summary>

| Metric | `goosew` (`v2026.5-2`, Ryzen 7 7800X3D) | Upstream C++ Goose (`v2026.5`) |
|---|---|---|
| **Everyday `-O2` dev builds** | **`3.3–14.0 ms`** (Direct Wasm, median **`6.05 ms`**) | `70.7–252.4 ms` (median `111.9 ms`, **`16×–23×` slower**) |
| **Multi-core throughput (`--jobs`)** | **`2.01–2.32M LOC/s`** wall (bit-identical across threads) | Single-threaded |
| **Self-compilation (`selfhost/`, `76.1k` LOC)** | **`192 ms*`** `--watch` · **`0.47 s*`** / **`0.55 s`** cold `-O0` Wasm64 · **`0.63 s`** 1-core CPU check (`302 MB` RSS) | `15.71 s` CPU check (`849 MB` RSS, **`25.0×` slower**) |
| **Large codebase (`squid-lang`, `147k–148k` LOC)** | **`513–596 ms`** `--watch` · **`2.05 s*`** / **`2.77 s`** cold `-O0` C emit · **`3.05 s`** 1-core CPU check (`992 MB` RSS) | `74.89 s` CPU check (`1,953 MB` RSS, **`24.6×` slower**) |
| **Native Clang C builds (`v2026.5-2`)** | **`1.53 s`** (`selfhost` 8u `-O0`) · **`3.01 s`** (`squid-lang` 16u `-O0`, **`3.74×`**) · **`14.72 s`** (`-O2`, 16u) | Monolithic single-TU C output |
| **Zero-Clang AOT (`wtime-aot x64`)** | **`7–41 ms`** `-O2` builds · beats Clang `-O2` on **4/6** kernels | Requires Clang + linker |
| **Upstream conformance (`v2026.5`)** | **`11,489 / 11,491`** (`0` unexpected · **`6,712 / 6,712`** split-native) | Sole language reference (no dialect fork) |

</details>

---

## Quick Start

### Option 1: Download a prebuilt release (`v2026.5-2`)

Every archive from [Releases](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.5-2) includes `goosew`, `stdlib`, `stdlib-web`, and `host/web`:

| Platform | Archive |
|---|---|
| Linux x64 | `goose-to-wasm-v2026.5-2-linux-x64.tar.gz` |
| macOS Apple Silicon | `goose-to-wasm-v2026.5-2-macos-arm64.tar.gz` |
| macOS Intel | `goose-to-wasm-v2026.5-2-macos-x64.tar.gz` |
| Windows x64 | `goose-to-wasm-v2026.5-2-windows-x64.zip` |
| Portable Wasm64 | `goose-to-wasm-v2026.5-2-wasm.tar.gz` · `goosew-v2026.5-2-wasm64.wasm` |

```sh
# Linux / macOS
tar -xzf goose-to-wasm-v2026.5-2-linux-x64.tar.gz
export PATH="$PWD/goose-to-wasm-v2026.5-2-linux-x64/bin:$PATH"
goosew --version
# goose-to-wasm v2026.5-2 (Goose v2026.5)
```

```powershell
# Windows (PowerShell)
Expand-Archive goose-to-wasm-v2026.5-2-windows-x64.zip -DestinationPath .
$env:PATH = "$PWD\goose-to-wasm-v2026.5-2-windows-x64\bin;$env:PATH"
goosew --version
```

```sh
# Portable Wasm64 compiler (runs anywhere Wasmtime runs)
python3 scripts/run_wasmtime.py goosew-v2026.5-2-wasm64.wasm -- --version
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

# Watch mode: keeps one compiler process resident and rebuilds on file edits
goosew main.goose --watch --jobs 8 -O0 -o build/main.wasm
goosew main.goose --watch --check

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
| **Build time (examples)** | **3–14 ms** (no C compiler needed) | **7–41 ms** (`wtime-aot`, zero LLVM/Clang) | `70–250 ms` (cached runtime + Clang/GCC) |
| **Build time (`selfhost`)** | **`0.47 s`** PGO\* / **`0.55 s`** unprofiled (`-O0` Wasm64) | **`1.5–2.1 s`** (`aarch64` / `x64` standalone) | **`0.49 s`** PGO\* / **`0.60 s`** unprofiled C emit + `1.53 s` split Clang `-O0` |
| **Runtime** | Near-native in Wasmtime (`host/rust`), `goose-wtime-aot`, safe-Rust `wtime`, or browsers | Zero-`libc` static ELF (beats Clang `-O2` on `sorting`, `sieve`, `maze`, `mandelbrot`) | Matches or edges out upstream Goose `v2026.5` `-O2` on `sorting`, `sieve`, `mandelbrot` |
| **Features** | Core language, root structs, `reusable[]` slice pools, `defer`, `const if`, `env.*` imports, memory32 & memory64 | Standalone Wasm32/Wasm64 + Goose OS/JSON imports (`--allow-files`), plus C-host projects via `host/wtime-aot` | Everything in Direct Wasm plus threads, stdlib `slice_pool` C externs, `--header`, `--shared` |

---

## Benchmarks

All numbers below come from dated reports on an AMD Ryzen 7 7800X3D (8C/16T) Linux host with bit-exact output verification. Separate Clang-23 PGO reference runs are labeled with `*`.

### 1. Everyday dev loop

Skipping the C compiler and linker turns `-O2` builds on everyday Goose programs into milliseconds (**`3.3–14.0 ms`** Direct Wasm, median **`6.05 ms`**, vs `70.7–252.4 ms`, median `111.9 ms`, with upstream Goose **`v2026.5`** `build --cc clang -O2` and a pre-warmed runtime cache):

![Everyday dev loop: goosew v2026.5-2 Direct Wasm vs upstream Goose v2026.5](bench/results/2026-12-04/v2026.5-benchmarks/everyday_dev_loop.svg)

### 2. Large codebases, incremental rebuilds & native C builds

`goosew` parallelizes lexing, parsing, typechecking, lifetime analysis, optimization, and Wasm/C emission (`--jobs auto` default) with **100% SHA-256 bit-identical output** across thread counts (`--jobs 1..16`), and combines resident `--watch`, on-disk `--cache-dir` (whole-program + per-island lifetime caches), and split `G_UNITS` native C compilation for fast turnaround on **`selfhost` (`76.1k` LOC)** and **`squid-lang` (`146.7k–148.2k` LOC)**:

![Large real-world Goose codebases: selfhost and squid-lang (goosew v2026.5-2 vs upstream Goose v2026.5)](bench/results/2026-12-04/v2026.5-benchmarks/large_codebases.svg)

<details><summary>Numbers &amp; source links</summary>

| Workload (`--jobs 8` unless noted, Ryzen 7 7800X3D) | Unprofiled Clang-23 `-O2` | PGO Reference\* | Source |
|---|---:|---:|---|
| Procedural multi-file → Direct Wasm `-O0` (`98.7k` / `246.8k` LOC) | **`49.2 / 106.1 ms`** (`2.01–2.32M LOC/s`) | — | [Throughput](bench/results/2026-11-26/compiler-throughput/README.md) |
| `selfhost` (`76.1k` LOC) — resident `--watch` scalar / structural edit (`-O0` Wasm64) | `318.7 ms` / `312.6 ms`† | **`191.8 ms`** / **`201.4 ms`**† | [`v2026.5` benchmarks](bench/results/2026-12-04/v2026.5-benchmarks/README.md) |
| `squid-lang` (`148.2k` LOC) — resident `--watch` structural / scalar edit (`-O0` Wasm64) | **`512.8 ms`** / **`596.4 ms`**† | `602.0 ms` / `617.7 ms`† (`445.7 ms` min) | [`v2026.5` benchmarks](bench/results/2026-12-04/v2026.5-benchmarks/README.md) |
| `selfhost` (`76.1k` LOC) — cold `-O0` Wasm64 / `-O0` C emit (`v2026.5-2`) | **`549.5 ms`** / **`601.2 ms`** | **`470.4 ms`** / **`491.8 ms`** | [`goosew` speed](bench/results/2026-12-04/goosew-compile-speed/README.md) · [Snapshot 87](selfhost/results/2026-12-04/snapshot-87/README.md) |
| `squid-lang` (`146.7k` LOC) — cold `-O0` / `-O2` C emit (`v2026.5-2`) | **`2.77 s`** / **`2.83 s`** | **`2.05 s`** / **`2.15 s`** | [`goosew` speed](bench/results/2026-12-04/goosew-compile-speed/README.md) · [Snapshot 87](selfhost/results/2026-12-04/snapshot-87/README.md) |
| Single-core `--check` CPU (`wait4`) vs upstream Goose `v2026.5` (`selfhost` / `squid-lang`) | **`0.63 s`** vs `15.71 s` (**`25.0×`**) · **`3.05 s`** vs `74.89 s` (**`24.6×`**) | — | [`v2026.5` benchmarks](bench/results/2026-12-04/v2026.5-benchmarks/README.md) |
| Split `clang-23` C build (`146.7k`-LOC `squid-lang`, 16 units, `v2026.5-2`) | **`3.01 s`** `-O0` (`3.74×`) · **`14.72 s`** `-O2` (`−8.3%`) | — | [Native C build speed](bench/results/2026-12-04/clang-compile-speed/README.md) |
| Split `clang-23` C build (`selfhost`, 8 units, `v2026.5-2`) | **`1.53 s`** `-O0` (`3.63×`) · **`9.06 s`** `-O2` (`−2.2%`) | — | [Native C build speed](bench/results/2026-12-04/clang-compile-speed/README.md) |

*†`--watch` ran under concurrent host `loadavg 23–35` (`8,303` reused typed / `8,227` reused Wasm bodies on `squid-lang`, 100% SHA-256 bit-exact).*

</details>

### 3. Production runtime speed

Fast dev builds do not trade away production speed. Across six `-O2` kernels on CPU 7 (100% bit-exact output; see the [2026-12-04 `v2026.5` report](bench/results/2026-12-04/v2026.5-benchmarks/README.md)), `goosew v2026.5-2` native Clang `-O2` matches or edges out upstream Goose **`v2026.5`** on `sorting`, `sieve`, and `mandelbrot`, while zero-LLVM [`wtime-aot`](https://github.com/mewhhaha/wtime) `x64` (`7–41 ms` builds) beats both native Clang `-O2` binaries on **4 of 6** kernels (`sorting`, `sieve`, `maze`, and strict IEEE-754 `mandelbrot`):

![Compiled program runtime at -O2: goosew v2026.5-2 vs upstream Goose v2026.5](bench/results/2026-12-04/v2026.5-benchmarks/runtime_speed.svg)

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

Releases are versioned **`v<goose-version>-<n>`** (currently **`v2026.5-2`**) and strictly track upstream [Goose](https://github.com/aardappel/goose) **`v2026.5`** as the sole language reference (`11,489 / 11,491` conformance rows passing, `6,712 / 6,712` **100%** split-native passing, `0` unexpected failures — only 2 documented wasm32 rows remain in `tests/conformance/known-gaps.json`).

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

- [`goosew v2026.5-2` vs upstream Goose `v2026.5` benchmarks: dev loop, runtime, `selfhost` & `squid-lang` (2026-12-04)](bench/results/2026-12-04/v2026.5-benchmarks/README.md)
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
