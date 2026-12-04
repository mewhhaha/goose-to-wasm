# Goose to Wasm

**A fast, self-hosted [Goose](https://github.com/aardappel/goose) compiler built for rapid edit-compile-run development.**

Compile Goose directly to **WebAssembly in milliseconds** — with no C compiler in your dev loop — and compile the exact same code to **native binaries or C libraries** when you ship.

**[Latest release: `v2026.5-2`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.5-2)** (tracks upstream Goose `v2026.5`) · **[Play all 9 official Goose examples in your browser](https://mewhhaha.github.io/goose-to-wasm/)** (WebGL2 + Web Audio + JSPI) · **[Compatibility tracker](docs/FEATURES.md)**

![Median build time across eight Goose examples at -O2 was 3.4 ms with goosew Direct Wasm and 79.3 ms with upstream native builds.](bench/results/2026-11-28/wtime-aot-and-codegen/readme_overview.svg)

<details><summary>Summary numbers (text table)</summary>

| Metric | `goosew` (`v2026.5-2`; earlier perf rows labeled) | Upstream C++ Goose |
|---|---|---|
| **Everyday `-O2` dev builds** | **`2–7 ms`** (Direct Wasm) | `51–177 ms` (**23×–26× slower**) |
| **Multi-core throughput (`--jobs`)** | **`2.01–2.32M LOC/s`** wall (bit-identical across threads) | Single-threaded |
| **Self-compilation (`selfhost/`, 47.4k–60k LOC)** | **`0.26–0.28 s`** (`0.23–0.26 s` PGO) · **`0.47 s`** `v2026.5-2` PGO `-O0` Wasm64 | `4.38–4.71 s` (**17×–19× slower**) |
| **Native Clang C & `goosew` compile speed (`v2026.5-2`, matched unprofiled Clang-23 `-O2` + labeled PGO ref)** | **`−65.9%` to `−73.3%`** (`2.94×–3.74×`) faster Clang `-O0` (`squid-lang` 16u **`11.27 → 3.01 s`**, `selfhost` 8u **`5.56 → 1.53 s`**) · **`−8.3%` to `−12.2%`** faster Clang `-O2` (`squid` 8u `19.25 → 16.90 s`, `blot2` 8u `13.94 → 12.35 s`) · **0** `-O2` runtime regression · **`goosew`** `−2.0%` to `−16.2%` wall / `−4.4%` to `−16.7%` CPU (`−13.5%` to `−45.0%` C backend, up to `−8.2%` peak RSS; PGO ref: **`2.05 s`** cold `146.7k`-LOC `squid-lang`, **`1.50 s`** cold `79.0k`-LOC `blot2`, **`0.47 s`** cold `selfhost` Wasm64) | Monolithic `g_initialize` & `-O0` `always_inline` |
| **C backend, lazy pool regions & parallel cold lifetimes (`v2026.4-16`, matched unprofiled Clang-23 `-O2`)** | **`−13.8%` to `−31.0%`** `backend_ns` & **`−19.8%` (`−2.50 s`)** `squid-lang` `u15` Clang `-O2` tail · **`6.34×`** faster `squidc --help` (`7.58 → 1.20 ms`, `1,167 → 5` mapped regions) & **`−6.1%` to `−15.4%`** across 7 `squidc` projects · **`−13.0%` to `−15.6%`** `selfhost` cold `lifetime_ns` (`−6.3%` to `−6.8%` wall), **`−5.4%`** `blot2` / **`−2.1%`** `squid` cold `lifetime_ns` (`--jobs 1 == 8` bit-exact) | Single-threaded lifetime checker & eager pool startup |
| **Native C preamble pruning (`v2026.4-15` / `6d0c6b0`, matched unprofiled Clang-23 `-O2`)** | **`−92.6%` to `−95.2%`** smaller C preambles (`42.42 → 2.04 MB` on `146.7k`-LOC `squid-lang`) · **`−2.8%` to `−13.5%`** `--jobs 8` `backend_ns` · **`−13.0%` to `−35.0%`** faster split Clang-23 builds (`16u -O2` `23.38 → 15.19 s`, `−38.7%` CPU) · **100% `.text` bit-identical** | Eager per-type C preamble |
| **`squid-lang` (formerly Blot2) Wasm64 (79.0k LOC, `v2026.4-14` / `891f726`, matched unprofiled Clang-23 `-O2`)** | **224.7 ms** `--watch` scalar (`−14.6%` vs `v2026.4-13`) · **289.4 ms** `--watch` structural (`−14.4%`) · **229.4 ms** rotating edit (`−25.4%`, `6,977` replayed bodies) · **0** wipes over 25 edits of 932 KiB `check.goose` (`309.8 ms` at edit 19, `−39.9%`) · **1.50 s** cold `-O0` · **1.62 s** cold `-O2` | — |
| **`squid-lang` (formerly Blot2) Wasm64 (79.0k LOC, `v2026.4-13` / `7416534` PGO ref)** | **1.89 s** cold `-O0` · **1.85 s** cold `-O2` · **22.5 ms** unchanged · **328.3 ms** `--watch` scalar · **398.3 ms** `--watch` structural (matched unprofiled `--watch`: **327.4 ms** scalar `−25.3%`, **355.7 ms** structural `−25.1%` vs `v2026.4-12`) | — |
| **`squid-lang` (formerly Blot2) Wasm64 (79.0k LOC, `v2026.4-12` PGO)** | **2.70 s** cold `-O0` · **2.07 s** cold `-O2` · **25.1 ms** unchanged · **700 ms** / **728 ms** `--watch` scalar · **805 ms** / **812 ms** `--watch` structural | — |
| **`squid-lang` (formerly Blot2) turnaround (edit → Fibonacci on O2 x64)** | **0.81 s** scalar edit · **0.92 s** structural edit (`v2026.4-12` PGO) | Earlier reference: 30.6 s Clang `-O0` · 98.8 s `-O2` |
| **Zero-Clang AOT (`wtime-aot x64`)** | **`5.7–19.3 ms`** builds · beats Clang `-O2` on **4/6** kernels (`sorting` `-24%`, `mandelbrot` `-19%`) · `--cache-dir` warm `--target aot-x64` hits cut rebuilds **`−35.7%` to `−48.1%`** (`selfhost` `853.8 → 443.1 ms`) | Requires Clang + linker |
| **Upstream conformance** | **`11,489 / 11,491`** (`0` unexpected · `6,712 / 6,712` **100%** split-native across Goose `v2026.5`) | Sole language reference (no dialect fork) |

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

### Option 2: Build from source (~41 s)

Requires Python 3 and a C compiler (`clang` default, or `gcc`), plus Node, Wasmtime, or [`host/wtime`](host/wtime/README.md) to run `.wasm` output.

```sh
python3 scripts/bootstrap.py --verify
export PATH="$PWD/build/bin:$PATH"
```

### Everyday commands

```sh
# 0. Built-in Goose language & CLI cheatsheet (for humans and coding agents)
goosew guide                  # or `goosew guide --cheatsheet`, `goosew guide --list`, `goosew guide <topic>`

# 1. Fast type & lifetime check (--error-format=json & --color supported)
goosew --check examples/sorting.goose

# 2. Instant dev compile & run via Direct Wasm (2–7 ms, no C toolchain)
goosew examples/squares.goose -O2 -o squares.wasm --run
# or pick a runner explicitly: --runner auto|wasmtime|winch|wtime-aot|wtime-aot-fast|wtime|node

# 3. Ship a zero-Clang static x64/AArch64 binary via wtime-aot (5–19 ms AOT build)
goosew examples/squares.goose --target aot-x64 -O2 -o squares --run
goosew examples/squares.goose --target aot-aarch64 --wasm-memory64 -O2 -o squares-arm64

# 4. Ship a native binary (via C)
goosew examples/squares.goose --target c -O2 --run

# 5. Embed in a C/C++/Rust host (exports + C header, no -rdynamic/-ldl)
goosew --emit-runtime goose_runtime.c
goosew app.goose --header app.h -O2 -o app.c
```

See [docs/GUIDE.md](docs/GUIDE.md) for `--cache-dir`, `--jobs`, `--wasm-memory64`, `--library`, `--shared`, `--stack-reserve`, and Binaryen compaction.

---

### Local development commands

Build the development compiler with `python3 scripts/bootstrap.py --verify`. When editing Goose, `--watch` keeps one compiler process alive and retries after errors. It observes imported modules, missing import candidates and embedded files. Native Linux builds subscribe to filesystem changes and also rescan file contents every 100 ms. Other hosts use the timed rescan. The default watch cache is `.goosew-cache` in the working directory.

```sh
build/bin/goosew main.goose --watch --jobs 8 -O0 -o build/main.wasm
build/bin/goosew main.goose --watch --check
build/bin/goosew fmt - < main.goose
build/bin/goosew lsp
python3 scripts/goose_wasm.py build main.goose --backend native --build-file main.build -o build/app
```

The native editor commands use upstream `goose` on `PATH`, or the executable named by `GOOSE_UPSTREAM`. The formatter accepts upstream’s arguments and the language server uses stdio. The native build driver accepts repeated `--build-file` options. Each sidecar resolves its paths relative to its own directory. It supports `c_sources`, `c_headers`, `c_include`, `c_defines`, `c_flags_cc` and `c_libs`, including their platform suffixes. GCC and Clang use `c_flags_cc`. Package compile flags apply only to the package’s C sources.

## Benchmarks

### 1. Everyday dev loop

Skipping the C compiler and linker turns `-O2` builds on everyday Goose programs into single-digit milliseconds (`2–7 ms` vs `51–177 ms` upstream):

![Everyday dev loop: Goose to Wasm Direct Wasm vs upstream C++ Goose](bench/results/2026-11-25/release-v2026.4-5/everyday_dev_loop.svg)

### 2. Large real-world codebases

In `v2026.5-2` (Snapshot 87, `2026-12-04`, two qualified batches — `f099476` and `caa263b` — both fixed-point verified with `0` non-native equivalence diffs and `222/222` unit tests), two orthogonal compile-time campaigns accelerated both downstream C compilation and `goosew` itself: (1) **Native C compile-time breakthrough (`f099476`):** redefining `GS_INLINE → inline` only under `!defined(__OPTIMIZE__)`, converting `g_ref`/`g_ptr`/`g_owner` to zero-call C macros, emitting constant scalar array literals as `static const` + `memcpy`, skipping empty `[]` global initializers + chunking `g_initialize()` across `G_UNITS`, and capped compile-cost unit weighting cut downstream split `clang-23` `-O0` builds by **`−65.9%` to `−73.3%`** (**`2.94×–3.74×`**, `146.7k`-LOC `squid-lang` 16u `11.27 → 3.01 s`, `selfhost` 8u `5.56 → 1.53 s`), cut `-O2` builds by **`−8.3%` to `−12.2%`** (`squid-lang` 8u `19.25 → 16.90 s`, `blot2` 8u `13.94 → 12.35 s`), sped up cold GCC split-unit qualification by **`4.29×`** (`1,898 → 442 s`), and preserved `0` `-O2` runtime regression (`34.64 → 34.56 ms`); and (2) **`goosew` compile-time breakthrough (`caa263b`, `0 / 10,526` equivalence diffs vs `f099476`):** fusing C capture/location/env AST walks + pre-sizing final C assembly, guarding lifetime post-scans, sharing 8 frozen lifetime arrays zero-copy via `const [>..]&` across parallel validation workers, and adding bounded in-place local + closed-SCC fixpoint settlement in `life_class_eval` cut matched unprofiled Clang-23 `-O2` `goosew` times across all 10 measured workloads (`squid-c-O0-j1` **`−16.2%`** wall / **`−16.7%`** CPU, `squid-c-O2-j8` **`−11.8%`** wall / **`−17.3%`** lifetimes, `squid-c-O0-j8` **`−37.1%`** C backend / **`−8.2%`** peak RSS, `blot2-c-O0-j8` **`−7.9%`** wall / **`−45.0%`** C backend, `blot2-c-O2-j8` **`−9.3%`** wall, `selfhost-c-O2-j8` **`−14.7%`** wall, `selfhost-wasm64-O0-j8` **`−15.0%`** wall / **`−17.4%`** vs `v2026.5-1`), 100% SHA-256 bit-identical (`--jobs 1 == --jobs 8`). In a separate 3-round PGO release-to-release reference (`v2026.5-1` → `v2026.5-2` PGO, `loadavg 6.3–7.5`), cold `--jobs 8` compiles dropped to **`2.05 s`** (`−12.7%`, C backend `−46.0%`) on `146.7k`-LOC `squid-lang`, **`1.50 s`** (`−8.2%`, `-O2` `−11.3%`) on `79.0k`-LOC `blot2`, and **`0.47 s`** (`−6.3%`, lifetimes `−12.6%`) on `selfhost` Wasm64. [Native C compile-speed report](bench/results/2026-12-04/clang-compile-speed/README.md) · [`goosew` compile-speed report](bench/results/2026-12-04/goosew-compile-speed/README.md) · [Snapshot 87 release evidence](selfhost/results/2026-12-04/snapshot-87/README.md)

In `v2026.4-16` (Snapshot 85, `2026-12-03`), three qualified compiler and native-runtime batches (`9bf69fe`, `fad69e2`, `4759685`, all `0` non-native equivalence diffs and fixed-point verified) accelerated every layer of large Goose builds: (1) SIMD `g_find_any`/`g_find_pair`, cycle-aware memoized `cc_concrete`, `O(emittable)` indirect-call scanning, and `GS_COLD_INIT` on `g_initialize` cut native C `backend_ns` by **`−13.8%` to `−31.0%`** and shaved **`−19.8%` (`−2.50 s`)** off the `squid-lang` `u15` Clang `-O2` tail (`−13.7%` on `blot2-O2-8u`); (2) lazy `g_pool_init` virtual region mapping in `native/pools.h` cut `squidc --help` from **`7.58 → 1.20 ms`** (**`6.34×`** faster, `1,167 → 5` mapped regions / `−99.6%` VM syscalls) and sped up 7 `squidc` projects by **`−6.1%` to `−15.4%`** with 100% bit-exact `.wasm`; and (3) 6-wave bottom-up multi-core parallel cold lifetime validation (`life_par_validate`, with giant-SCC peel-off, lazy LIFO ancestor mapping, and exact-diagnostic serial fallback) cut cold `--jobs 8` `lifetime_ns` by **`−15.6%`** native / **`−13.0%`** Wasm64 on `selfhost` (`−6.3%` / `−6.8%` wall), **`−5.4%`** on frozen `blot2` (`−3.5%` wall; `--watch` `−3.4%`/`−3.7%`), and **`−2.1%`** on `squid-lang` (`−1.1%` wall), 100% bit-exact `--jobs 1 == --jobs 8`. [C backend & cold init](bench/results/2026-12-03/c-backend-and-cold-init/README.md) · [Lazy pool regions](bench/results/2026-12-03/lazy-pool-regions/README.md) · [Parallel lifetime validation](bench/results/2026-12-03/parallel-lifetime-validation/README.md) · [Snapshot 85 release evidence](selfhost/results/2026-12-03/snapshot-85/README.md)

In `v2026.4-15` (Snapshot 84, `2026-12-03`), demand-driven native C preamble pruning (`6d0c6b0`, parallel L1-cached worker helper scanning + zero-copy bucket assembly, 0 non-native equivalence diffs, 217/217 unit tests) cut emitted C preambles by **`−92.6%` to `−95.2%`** (`selfhost` `10.37 → 0.77 MB`, frozen `blot2` `37.16 → 1.96 MB`, `146.7k`-LOC `squid-lang` `42.42 → 2.04 MB`, total C `−19.7%` to `−34.2%`), sped up `--jobs 8` `goosew` C emission by **`−2.8%` to `−13.5%` `backend_ns`** (`squid-lang` wall `−7.4%`, bit-identical `--jobs 1 == --jobs 8`), and cut downstream split `clang-23` build times by **`−13.0%` to `−35.0%` wall / `−14.6%` to `−38.7%` CPU** (`squid-lang` 16-unit `-O2` `23.38 → 15.19 s`, 8-unit `-O2` `22.42 → 17.39 s`, 8-unit `-O0` `15.03 → 11.48 s`, `selfhost` 8-unit `-O2` `9.25 → 8.05 s`) with **100% bit-identical `.text` machine code** across all 49 compiled `.o` units. [2026-12-03 dead-preamble pruning report & paired data](bench/results/2026-12-03/dead-preamble-pruning/README.md) · [Snapshot 84 release evidence](selfhost/results/2026-12-03/snapshot-84/README.md)

In `v2026.4-14` (Snapshot 83, `2026-12-03`), three qualified batches (`4fcd5aa`, `182deee`, `891f726`, all `0 / 10,061` equivalence diffs, fixed-point verified, 31/31 incremental tests) expanded resident `--watch` checked-body replay to mutually recursive SCCs, named constants, and replay-build admission (`4,856 → 6,977` replayed bodies across rotating edits), switched `watch_wasm` and resident `.isl` columns to zero-copy with per-function watch lifetime FP caching, replaced the whole-cache watch wipe with per-path superseded-version compaction across all 10 checker backing arenas, and enabled `--cache-dir` intermediate-Wasm reuse for direct `--target aot-x64` / `--target aot-aarch64` builds. In 5-round matched unprofiled Clang-23 `-O2` paired runs versus `v2026.4-13` (`taskset -c 0-7`, 100% bit-exact), resident `--watch` rebuilds dropped to **`224.7 ms`** (`−14.6%`, `1.17×`) scalar, **`289.4 ms`** (`−14.4%`, `1.17×`) structural, **`240.6 ms`** (`−17.7%`, `1.22×`) on 235 KiB `core`, and **`229.4 ms`** (`−25.4%`, `1.34×`) on rotating edits on frozen 79.0k-line `squid-lang` (formerly Blot2), and to **`105.1 ms`** (`−26.4%`, `1.36×`) scalar / **`168.0 ms`** (`−15.0%`, `1.18×`) structural on `selfhost/`. Across 25 consecutive edits to 932 KiB `check/check.goose`, full-cache wipes dropped from 1 to **0** (`309.8 ms` vs `515.8 ms` at edit 19, `−39.9%`, RSS plateau `1,484–1,515 MiB`), and warm direct `--target aot-x64 --cache-dir` rebuilds dropped **`−48.1%`** on `selfhost/` (`853.8 → 443.1 ms`, `5/5` hits) and **`−35.7%`** on `examples/sorting.goose` (`30.2 → 19.4 ms`). Five cold lifetime solver prototypes were also measured and preserved as rejected experiments rather than shipping regressions. [2026-12-02 roadmap batches report, paired tables, and rejected Batch D experiments](bench/results/2026-12-02/roadmap-batches/README.md) · [Snapshot 83 release evidence](selfhost/results/2026-12-03/snapshot-83/README.md)

![Resident --watch, 25-edit long-session, and direct-AOT cache results vs v2026.4-13](bench/results/2026-12-02/roadmap-batches/watch-and-aot-speedup.svg)

In `v2026.4-13` (Snapshot 82, `2026-12-02`), three qualified compile-speed batches — `-O2` optimizer prepass & inline cost caching (`−33.1%` optimizer phase on `squid-lang`, formerly Blot2, `-O2`), cold lifetime solver memos & cross-pass discovery skipping, and resident `--watch` checked-body replay plus an O(1) parallel Wasm body cache (with soundness hardening from four independent reviews) — cut matched unprofiled Clang-23 `-O2` `--watch` rebuilds on the frozen 79.0k-line `squid-lang` (Blot2) workload by **`−25.3%` scalar** (`407.8 → 327.4 ms`, paired `−103.1 ms`, `be −8.4 ms`) and **`−25.1%` structural** (`457.7 → 355.7 ms`, paired `−115.0 ms`, `85/108` `.isl` hits, `be −7.2 ms`) versus `v2026.4-12`, and cut cold `squid-lang` `-O2` (8 jobs) by **`−11.7%`** (`2,021.6 → 1,846.9 ms`) and cold `-O0` (1 job) by **`−21.0%`** (`3,001.5 → 2,371.6 ms`) with `0 / 10,061` equivalence diffs. In a separate 5-round PGO reference run of `7416534` (shared-host load `7.8–11.7`), `squid-lang` compiled in **`1.89 s`** cold `-O0`, **`1.85 s`** cold `-O2`, **`22.5 ms`** unchanged `--cache-dir`, **`328.3 ms`** `--watch` scalar, and **`398.3 ms`** `--watch` structural. [2026-12-02 compile-speed report, tables, and rejected experiments](bench/results/2026-12-02/compile-speed-main/README.md) · [Snapshot 82 release evidence](selfhost/results/2026-12-02/snapshot-82/README.md)

![Paired compile-speed results on frozen Blot2 comparing v2026.4-12 with 2026-12-02 (7416534)](bench/results/2026-12-02/compile-speed-main/compile-speed.svg)

The earlier release table uses five paired builds on the frozen 79.0k-line Blot2 workload. [Snapshot 81 release measurements](selfhost/results/2026-11-29/snapshot-81/README.md) · [Published Linux download measurements](selfhost/results/2026-11-29/snapshot-81/README.md#published-linux-downloads)

![Blot2 rebuild and end-to-end times with the profiled release compilers](selfhost/results/2026-11-29/snapshot-81/blot2-edits.svg)

After Snapshot 80, five paired unprofiled runs on the same frozen Blot2 source took **736 ms** from a scalar edit to a completed Fibonacci build (previously **881 ms**), and **882 ms** for a structural edit (previously **1,041 ms**). Compiling Blot2 itself to Wasm64 took **634 ms** and **763 ms**, respectively. [Matched measurements and compiler/host breakdown](bench/results/2026-11-29/snapshot80-followups/README.md)

![Blot2 edit-to-Fibonacci times](bench/results/2026-11-29/snapshot80-followups/turnaround.svg)

On the frozen 79.0k-line Blot2 workload, a structural edit took **643 ms** with `v2026.4-11` and **750 ms** with `v2026.4-10`. [Snapshot 80 release comparison](selfhost/results/2026-11-29/snapshot-80/README.md#blot2-release-comparison)

![Paired Blot2 scalar and structural rebuild times on v2026.4-10 and v2026.4-11](selfhost/results/2026-11-29/snapshot-80/blot2-edits.svg)

The November 29 `v2026.4-10` PGO reference runs measure five runs on the frozen 79.0k-LOC Blot2 input on a quiet host (`loadavg 3.1–3.5`): **`1.62 s`** cold `-O0`, **`1.72 s`** cold `-O2`, **`17.2 ms`** unchanged (`--cache-dir` + warning replay + SHA-NI), **`464.1 ms`** scalar edit (**`654.6 ms`** end-to-end O2 x64, **`368.2 ms`** under `--watch`), and **`630.4 ms`** structural edit (**`838.0 ms`** end-to-end O2 x64, **`517.9 ms`** under `--watch`). In paired matched-unprofiled runs, warning-cache replay cut unchanged warning-bearing rebuilds from `1,582 ms` to `121 ms` under heavy load (`warnings.svg`), x86 SHA-NI cut unchanged cached hits a further **`-56.1%`** (`40.5 → 17.8 ms`) and trimmed one-shot edited rebuilds (`551.2 → 521.2 ms` scalar, `747.3 → 711.9 ms` structural), and resident `--watch` (`171/172` modules reused) saved a further `-8.2%` scalar / `-13.5%` structural (`rebuilds.svg`). Full paired tables, quiet-host PGO references, machine loads, and preserved rejected checker experiments are in the [Blot2 rebuild report](bench/results/2026-11-29/blot2-rebuilds/README.md).

Across the completed changes through `caeadd9`, five matched eight-core builds took **638 ms** for a scalar edit and **780 ms** for a structural edit, versus **653 ms** and **898 ms** on Snapshot 79. Cold O0 took **2.35 s** on this shared host, versus **2.36 s**. Both compilers used Clang 23 without profile feedback. [Combined comparison, including watch and AOT](bench/results/2026-11-29/compile-speed-campaign/README.md#combined-comparison-with-snapshot-79)

A follow-up to Snapshot 79 cut structural Blot2 rebuilds from **657 to 587 ms** and structural watch rebuilds from **575 to 473 ms**. Scalar watch rebuilds took 394 and 410 ms respectively. Both compilers used matched, unprofiled Clang 23 builds. [Timings and correctness checks](bench/results/2026-11-29/compile-speed-campaign/README.md)

![Structural and scalar Blot2 rebuilds with the revised lifetime cache](bench/results/2026-11-29/compile-speed-campaign/structural.svg)

A resident `goose-wtime-aot --module-list` host ran edited Blot2 and built Fibonacci in **192 ms** after a scalar edit and **197 ms** after a structural edit. Starting a fresh host took 210 and 219 ms respectively. [Runner usage](host/wtime-aot/README.md) · [Paired measurements](bench/results/2026-11-29/compile-speed-campaign/README.md#watch-parsing-and-aot-execution)

On native Linux, filesystem notifications reduced the time from an editor save to the first read of the changed Blot2 file from **65 to 4 ms** in seven paired builds. Save-to-Wasm time went from **567 to 537 ms**. [Editor-save measurements](bench/results/2026-11-29/compile-speed-campaign/README.md#editor-saves-on-linux)

![Blot2 host execution after edits](bench/results/2026-11-29/compile-speed-campaign/host-session.svg)

![Blot2 SHA-NI cache and --watch rebuilds](bench/results/2026-11-29/blot2-rebuilds/rebuilds.svg)

Computing which aggregate types can hold references in a single graph pass cut Blot2 type preparation from **22.1 to 7.5 ms**. In five paired eight-job builds, scalar edits took **665 → 644 ms** and structural edits **751 → 730 ms**. Cold and watch timings varied across runs. [Phase and application measurements](bench/results/2026-11-29/compile-speed-campaign/README.md#lifetime-preparation)

![Median unchanged Blot2 rebuild time with four compiler warnings](bench/results/2026-11-29/blot2-rebuilds/warnings.svg)

Combining `--jobs`, `--cache-dir` (whole-build + `.life` lifetime certificates), compacted Direct Wasm64 (`8.08 MiB`), and [`goose-wtime-aot --inc-cache`](host/wtime-aot/README.md) (per-function incremental O2 x64 AOT — automatically wired when passing `--cache-dir --runner wtime-aot --run`) turns half-minute to minute-and-a-half C rebuilds into **sub-second edit → native x64 execution** (`0.74–0.86 s` on 79.0k-LOC Blot2, beating Winch `--fast-jit` by `100–165 ms` while running full O2 native machine code):

![Blot2 79.0k LOC: breaking 1 second from Goose edit to O2 native x64 execution](bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/blot2_subsecond_turnaround.svg)

![Edited 8.08 MiB Blot2 hosted compile and run across engines](bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/blot2_hosted_engines.svg)

| Codebase & scenario (`--jobs 8`, Ryzen 7 7800X3D) | Unprofiled | Fresh PGO\* | vs Upstream C++ |
|---|---:|---:|---|
| **`selfhost/`** (`47.4k LOC`) — `--check` / `-O0` Wasm64 | **`0.26 / 0.28 s`** | **`0.23 / 0.26 s`** | **16.9×–19.4×** vs `4.38–4.71 s` |
| **`selfhost/`** (`57.5k LOC`, `v2026.4-7`) — `-O2` Wasm64 (`6.31 MiB`) | **`0.74 s`** | **`0.67 s`** | `1.32 s` standalone x64 self-compile |
| **`blot2`** (`79.0k LOC`) — edited `compile.goose` → **O2 x64 run** (`--inc-cache`) | **`0.758 s`** (`538 + 219 ms`) | **`0.742 s`** (`522 + 219 ms`) | **40×–133×** vs `30.6 / 98.8 s` |
| **`blot2`** (`79.0k LOC`) — edited `check.goose` (932 KB) → **O2 x64 run** | **`0.785 s`** (`549 + 236 ms`) | **`0.759 s`** (`523 + 236 ms`) | **39×–130×** vs `30.6 / 98.8 s` |
| **`blot2`** (`79.0k LOC`) — edited `--cache-dir` + Winch `--fast-jit` | **`0.902 s`** (`538 + 363 ms`) | **`0.886 s`** (`522 + 363 ms`) | **34×–112×** vs `30.6 / 98.8 s` |
| **`blot2`** (`79.0k LOC`) — `--check` (edited `.life` hit) | **`0.48–0.49 s`** (`101 ms` life) | **`0.47 s`** | **22×** vs `10.73 s` |
| **`blot2`** (`79.0k LOC`) — warm unchanged (`wtime-aot --cache` / CPU 7) | **`167–239 ms`** (8c) / **`92–100 ms`** (1c) | — | **Bit-exact SHA-256** across engines |

Blot2 emits **`8.08 MiB`** at `-O0` (`1.65 s` / `1.59 s` PGO\* cold) and **`12.45 MiB`** at `-O2`; `goose-wtime-aot --inc-cache` recompiles a 1-function edit across 7,961 functions in **`60–81 ms`** (`3.7–117 KB` `.delta`).

In `v2026.4-9`, two compile-time campaigns further accelerate incremental development (matched unprofiled Clang 23 `-O2`, 5 alternating rounds, `0 / 10,061` equivalence diffs):

- **[Compile-time perf (2026-11-28)](bench/results/2026-11-28/compile-time-perf/README.md):** Cuts warm `--cache-dir` hits on `selfhost/` by **`-55.6%`** (`53.4 → 23.7 ms`), edited `selfhost/` `.life` builds by **`-21.8%` to `-23.4%`** (`322.5 → 252.1 ms` `-O0`, `262.0 → 200.6 ms` `--check`), and edited Blot2 builds by **`-14.1%` to `-21.7%`** (`729.6 → 571.6 ms` `compile.goose -O0`, `600.9 → 496.7 ms` `check.goose --check`, `-25%` to `-28%` `.life` phase and `-13%` to `-19%` pure typecheck).
- **[Per-island incremental lifetime cache `is_*.isl` (2026-11-28)](bench/results/2026-11-28/arch-parallel-incremental/README.md):** For **real structural ref-bearing edits** that miss the whole-program `.life` certificate, caches settled per-island / per-SCC lifetime summaries on disk (`5.01 MiB` Blot2, `832 KiB` `selfhost/`), cutting Blot2 structural-edit lifetime analysis by **`4.87×–5.29×`** (`1,657 → 340 ms` `compile.goose`, `1,968 → 372 ms` `check.goose`) and total compile time by **`-61.1%` to `-64.6%`** (**`2,172 → 845 ms`** / **`2,535 → 909 ms`** `-O0`, **`1.13–1.30 s`** end-to-end with `goose-wtime-aot --inc-cache`), and cutting `selfhost/` structural edits by **`-45.7%` to `-49.8%`** (`574.6 → 288.2 ms` `--check`, `664.4 → 360.9 ms` `-O0`, `100%` island coverage).

![Blot2 structural ref-bearing edits with per-island .isl cache](bench/results/2026-11-28/arch-parallel-incremental/blot2_structural_isl_perf.svg)

![Blot2 end-to-end structural edit to O2 native x64 run](bench/results/2026-11-28/arch-parallel-incremental/blot2_structural_e2e.svg)

![selfhost structural .isl hit and cold/warm stability](bench/results/2026-11-28/arch-parallel-incremental/selfhost_isl_and_regression.svg)

![Blot2 frontend and .life hit compile-time speedup](bench/results/2026-11-28/compile-time-perf/blot2_compile_perf.svg)

![selfhost cache identity, .life hit, and cold compilation](bench/results/2026-11-28/compile-time-perf/selfhost_and_cache_perf.svg)

```sh
# Compile Blot2 directly to Wasm64 (1.59–1.65 s cold · 0.52–0.55 s edited .life hit)
goosew compiler-goose/src/main.goose --stdlib blot-stdlib \
  --target wasm-direct --wasm-memory64 --wasm-max-pages 65536 \
  --library --reachable-program --expansion-node-limit 1000000 \
  --cache-dir build/goose-cache -O0 -o blot2.wasm

# Run O2 native x64 incrementally via goose-wtime-aot (60 ms compile + 153 ms run = 219 ms)
host/wtime-aot/target/release/goose-wtime-aot --inc-cache build/wtime-inc blot2.wasm \
  --entry blot_goose_main -- \
  build-project benchmarks/idiomatic/fibonacci.blot fib.wasm \
  --std-root std --prelude std/prelude.blot
```

### 3. Multi-core compiler throughput

`goosew` packs its AST into cache-line structures (`32 B Token`, `64 B Node`) and parallelizes I/O, parsing, typechecking, pure lifetimes, optimization, and Wasm/C emission (`--jobs auto` default) with **100% SHA-256 bit-identical output** across thread counts (`--jobs 1..16`):

![Compiler throughput: multi-core LOC/s scaling and real large codebases](bench/results/2026-11-26/compiler-throughput/compiler_throughput.svg)

| Workload (Ryzen 7 7800X3D, matched unprofiled Clang 23 `-O2`) | Wall Time | Throughput | Peak RSS |
|---|---:|---:|---|
| Procedural multi-file → Direct Wasm `-O0` (`98.7k` / `246.8k LOC`) | **`49.2 / 106.1 ms`** | **`2.01–2.32M LOC/s`** (`2.59M` compile) | **-36% to -55%** vs `v2026.4-3` |
| Procedural multi-file → Native C (`98.7k` / `246.8k LOC`, `--jobs auto`) | **`73.4 / 187.5 ms`** | **`1.32–1.35M LOC/s`** (**4.7×–4.9×**) | **-45% to -50%** on `selfhost` |
| `selfhost` (`47.4k`) & `blot2` (`79.0k`) Wasm64 vs `v2026.4-3` | `0.58 s` / `2.54 s` | **7.5×** (`selfhost`) · **6.4×** Wasm backend | Up to **-57%** lower peak RSS |

### 4. Production runtime speed

Fast dev builds do not trade away production speed. Native `-O2` binaries match or edge out upstream C++ Goose (all bit-exact), and Direct Wasm runs near-native in Wasmtime or ahead-of-time via [`wtime-aot`](https://github.com/mewhhaha/wtime) (`5.7–19.3 ms` zero-LLVM `x64` builds beating native Clang `-O2` on **4 of 6** benchmarks — `life`, `sieve`, `maze`, and strict IEEE-754 `mandelbrot` at `2.266 s` vs `2.510 s` — while cutting `sorting` by **`-24.1%`** to `36.9 ms`, 20% faster than Wasmtime and within 3.6% of Clang `-O2`, in the [2026-11-28 `v2026.4-7` report](bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/README.md)):

![wtime-aot x64 codegen improvements across 6 benchmarks on CPU 7](bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/runtime_wtime_aot_v2026_4_7.svg)

![Direct Wasm codegen and BCE: -O2 binary sizes and wtime-aot x64 cold builds](bench/results/2026-11-28/wtime-aot-and-codegen/wasm_size_and_aot_build.svg)

*\*Separate fresh Clang-23 PGO reference runs are labeled explicitly. Full methodology, pinned SHAs, raw JSON, and preserved rejected experiments live in the [2026-11-29 Blot2 rebuilds report](bench/results/2026-11-29/blot2-rebuilds/README.md), [2026-11-28 per-island `.isl` report](bench/results/2026-11-28/arch-parallel-incremental/README.md), [2026-11-28 compile-time perf report](bench/results/2026-11-28/compile-time-perf/README.md), [2026-11-28 sub-second Blot2 & `wtime-aot` report](bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/README.md), [2026-11-28 `wtime-aot` & codegen report](bench/results/2026-11-28/wtime-aot-and-codegen/README.md), [2026-11-27 four-levers report](bench/results/2026-11-27/four-levers-campaign/README.md), [compiler throughput study](bench/results/2026-11-26/compiler-throughput/README.md), and the [archive](#benchmark--evidence-archive) below.*

---

## Choosing a Target

| | Direct Wasm (`--target wasm-direct`, default) | Native AOT (`--target aot-x64` / `aot-aarch64`) | Native C (`--target c` / `--backend native`) |
|---|---|---|---|
| **Best for** | Instant edit-run dev loops, large-project iteration, browsers/sandboxes | Zero-Clang static Linux `x64`/`aarch64` binaries & hosted Wasm64 AOT (`goose-wtime-aot`) | Production binaries, servers, maximum single-thread speed, C libraries |
| **Build time (examples)** | **2–7 ms** (no C compiler needed) | **5–19 ms** (`wtime-aot`, zero LLVM/Clang) | `135–440 ms` (cached runtime + Clang/GCC) |
| **Build time (57.5k LOC)** | **0.63 s** (`selfhost` `-O2` Wasm64) | **2.1 s** (`x64`) / **1.5 s** (`aarch64` cross) | **`0.62 s`** C emit + parallel C compile |
| **Runtime** | Near-native in Wasmtime (`host/rust`), `goose-wtime-aot` (`host/wtime-aot`), safe-Rust `wtime` (`host/wtime`), or browsers | Zero-`libc` static ELF (`1.12 s` standalone self-compile; beats Clang `-O2` on `life`, `sieve`, `maze`) | Matches or edges out upstream C++ Goose `-O2` |
| **Features** | Core language, root structs, `reusable[]` slice pools, `defer`, `const if`, `env.*` imports, memory32 & memory64 | Standalone Wasm32/Wasm64 + Goose OS/JSON imports (`--allow-files`), plus 84-import Blot2 via `host/wtime-aot` | Everything in Direct Wasm plus threads, stdlib `slice_pool` C externs, `--header`, `--shared` |

---

## Foreign C Functions as Wasm Host Imports

Goose `extern fn` declarations lower directly to standard WebAssembly imports in module **`"env"`** (`(import "env" "<name>" (func ...))`), so C-backed projects like **`squid-lang`** (formerly [`mewhhaha/blot2`](https://github.com/mewhhaha/blot2)) run in Wasm without changing Goose source:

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

Releases are versioned **`v<goose-version>-<n>`** (currently **`v2026.5-2`**) and strictly track upstream [Goose](https://github.com/aardappel/goose) **`v2026.5`** as the sole language reference (`11,489 / 11,491` conformance rows passing, `6,712 / 6,712` **100%** split-native passing, `0` unexpected failures — only the 2 documented wasm32 rows remain in `tests/conformance/known-gaps.json`).

| Topic | Documentation |
|---|---|
| CLI flags, `--cache-dir`, targets & compaction | [docs/GUIDE.md](docs/GUIDE.md) |
| Native Rust Wasmtime host (Winch `--fast-jit`, `.cwasm`, `squid-lang`/Blot2 imports) | [host/rust/README.md](host/rust/README.md) |
| Native `wtime-aot` host (zero-LLVM x64 AOT, `--fast`, `--cache`, `--inc-cache`, `squid-lang`/Blot2 imports) | [host/wtime-aot/README.md](host/wtime-aot/README.md) |
| Safe-Rust `wtime` host (`#![forbid(unsafe_code)]`, Wasm32/Wasm64) | [host/wtime/README.md](host/wtime/README.md) |
| Browser runtime & drop-in `stdlib-web` (WebGL2, Audio, JSPI) | [host/web/README.md](host/web/README.md) · [stdlib-web/README.md](stdlib-web/README.md) |
| Upstream Goose & `squid-lang` (Blot2) compatibility tracker | [docs/FEATURES.md](docs/FEATURES.md) |
| Self-hosted compiler, Snapshot 87 seed & bootstrap | [selfhost/README.md](selfhost/README.md) |
| Conformance, qualification & runnable examples | [tests/README.md](tests/README.md) · [examples/README.md](examples/README.md) |
| Contributing, Code of Conduct & Security | [CONTRIBUTING.md](CONTRIBUTING.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [SECURITY.md](SECURITY.md) |

### Benchmark & evidence archive

<details><summary>All dated compiler, runtime, and Blot2 studies under <code>bench/results/</code></summary>

- [`goosew` compile-time breakthrough (fused single-pass C capture/location/env analysis + pre-sized assembly, guarded lifetime post-scans, zero-copy `const [>..]&` parallel validation worker arrays, in-place local + closed-SCC fixpoint settlement): **`−2.0%` to `−16.2%`** wall / **`−4.4%` to `−16.7%`** CPU across all 10 workloads (`squid-c-O2-j8` `−11.8%` wall / `−17.3%` lifetimes, `squid-c-O0-j1` `−16.2%` wall, `blot2-c-O0-j8` `−7.9%` wall / `−45.0%` C backend, `selfhost-wasm64-O0-j8` `−15.0%` wall / `−17.4%` vs `v2026.5-1`, up to `−8.2%` peak RSS, `0 / 10,526` equivalence diffs vs `f099476`, and preserved rejected experiments) (2026-12-04)](bench/results/2026-12-04/goosew-compile-speed/README.md)
- [Native C compile-time breakthrough (`!__OPTIMIZE__` `GS_INLINE → inline`, `g_ref`/`g_ptr` macros, `static const` scalar arrays, chunked `g_initialize`, capped compile-cost unit weighting): **`−65.9%` to `−73.3%`** (`2.94×–3.74×`) faster Clang `-O0` (`squid` 16u `11.27 → 3.01 s`, `selfhost` 8u `5.56 → 1.53 s`), **`−8.3%` to `−12.2%`** faster Clang `-O2` (`squid` 8u `19.25 → 16.90 s`, `blot2` 8u `13.94 → 12.35 s`), `4.29×` faster GCC split-unit qualification, 0 `-O2` runtime regression (2026-12-04)](bench/results/2026-12-04/clang-compile-speed/README.md)
- [Multi-core parallel cold lifetime validation (`life_par_validate`): 6-wave bottom-up SCC validation with lazy LIFO ancestor mapping and giant-SCC peel-off (`selfhost` `−15.6%` `lifetime_ns` / `−6.3%` native wall, `−13.0%` / `−6.8%` Wasm64 wall; `blot2 -O0` `−5.4%` life / `−3.5%` wall; `squid -O0` `−2.1%` life / `−1.1%` wall, 100% bit-exact `--jobs 1 == 8` and preserved rejected experiments) (2026-12-03)](bench/results/2026-12-03/parallel-lifetime-validation/README.md)
- [Lazy `g_pool_init` virtual region mapping (`native/pools.h`): `squidc --help` `7.58 → 1.20 ms` (`6.34×`, `1,167 → 5` mapped regions / `−99.6%` VM syscalls), `−6.1%` to `−15.4%` faster across 7 `squidc` projects with 100% bit-exact `.wasm` output (2026-12-03)](bench/results/2026-12-03/lazy-pool-regions/README.md)
- [Native C backend hotspots & cold `g_initialize`: SIMD `g_find_pair`/`g_find_any`, memoized `cc_concrete`, `GS_COLD_INIT` (`−13.8%` to `−31.0%` `backend_ns`, `−19.8%` / `−2.50 s` on `squid-lang` `u15` Clang tail, `−13.7%` `blot2-O2-8u`) (2026-12-03)](bench/results/2026-12-03/c-backend-and-cold-init/README.md)
- [Demand-driven native C preamble pruning: `−92.6%` to `−95.2%` smaller preambles, `−2.8%` to `−13.5%` `--jobs 8` `backend_ns`, `−13.0%` to `−35.0%` faster split Clang-23 builds (`146.7k`-LOC `squid-lang` 16u `-O2` `23.38 → 15.19 s`, `−38.7%` CPU), 100% `.text` bit-identical (2026-12-03)](bench/results/2026-12-03/dead-preamble-pruning/README.md)
- [Roadmap batches (`v2026.4-14`): expanded `--watch` checked-body replay (`6,977` bodies), zero-copy watch Wasm/`.isl`, per-path arena compaction (`0` wipes over 25 edits), `--cache-dir` direct-AOT reuse (`−48.1%`), and rejected Batch D experiments (2026-12-02)](bench/results/2026-12-02/roadmap-batches/README.md)
- [Compile-speed main (`v2026.4-13`): `-O2` optimizer prepass & inline cost cache, cold lifetime memos, resident `--watch` replay + parallel Wasm body cache (`−25.3%` scalar / `−25.1%` structural) (2026-12-02)](bench/results/2026-12-02/compile-speed-main/README.md)
- [Blot2 rebuilds: warning-cache replay, x86 SHA-NI cache hashing (`40.5 → 17.8 ms`), resident `--watch` (`478.5 ms` scalar / `615.9 ms` structural), and preserved rejected checker experiments (2026-11-29)](bench/results/2026-11-29/blot2-rebuilds/README.md)
- [Per-island incremental lifetime cache (`is_*.isl`) & architecture study (`v2026.4-9`): `4.87×–5.29×` faster Blot2 (`-61%` to `-65%` total) and `3.92×–4.16×` faster `selfhost/` (`-46%` to `-50%` total) on structural ref-bearing edits, plus preserved negative findings (2026-11-28)](bench/results/2026-11-28/arch-parallel-incremental/README.md)
- [Compile-time perf (`v2026.4-9`): `-55.6%` warm `--cache-dir` hits, `-21.8%` to `-23.4%` edited `selfhost/` & `-14.1%` to `-21.7%` edited Blot2 via ARX cache identity, parallel `.life` hit, O(1) extras/specializations & scratch body re-parse (2026-11-28)](bench/results/2026-11-28/compile-time-perf/README.md)
- [Sub-second Blot2 turnaround & `wtime-aot x64` codegen (`v2026.4-7`) — `0.74–0.86 s` edited Blot2 → O2 native x64 run (`.life` + `--inc-cache`), `-24.1%` `sorting` & `-18.8%` `mandelbrot` (2026-11-28)](bench/results/2026-11-28/blot2-subsecond-and-wtime-aot/README.md)
- [`wtime-aot` integration & Direct Wasm codegen / BCE — `-33%` to `-69%` smaller `-O2` `.wasm`, `-10%` to `-27%` faster AOT builds, `-6%` `sudoku` & `-2.7%` standalone Wasm64 self-compile (2026-11-28)](bench/results/2026-11-28/wtime-aot-and-codegen/README.md)

- [Four-levers optimization campaign — 1.87–1.98 s cold / 0.89–0.98 s edited Blot2 turnaround, `-62%` Wasm64 & Winch `--fast-jit` (2026-11-27)](bench/results/2026-11-27/four-levers-campaign/README.md)
- [Lifetime optimization campaign — 2.17–2.36 s Blot2 turnaround, 1.56–1.75 s emit & 0.24–0.26 s selfhost (2026-11-27)](bench/results/2026-11-27/lifetime-campaign/README.md)
- [Blot2 `98f277f2` turnaround campaign — 2.63–2.79 s total (`--fast-jit`, -57% Wasm64, parallel lifetimes & `--cache-dir`) (2026-11-27)](bench/results/2026-11-27/blot2-turnaround/README.md)
- [Multi-core compiler throughput campaign — 2.32M LOC/s wall, 2.59M LOC/s compile, 6.9× C backend & 7.5×–8.2× selfhost (2026-11-26)](bench/results/2026-11-26/compiler-throughput/README.md)
- [Production runtime speed with `wtime-aot` `v0.1.5` (`x64` & safe Rust) (2026-11-25)](bench/results/2026-11-25/runtime-with-wtime/README.md)
- [Release `v2026.4-5` qualification & chart provenance (2026-11-25)](bench/results/2026-11-25/release-v2026.4-5/README.md)
- [Blot2 HEAD `98f277f2` Direct Wasm64 + fast `goose-wasmtime` & `goose-wtime` turnaround (2026-11-25)](bench/results/2026-11-25/blot2-head-98f277f2/README.md)
- [Release `v2026.4-4` head-to-head vs `v2026.4-3` & upstream C++ Goose (2026-11-25)](bench/results/2026-11-25/release-v2026.4-4/README.md)
- [Direct Wasm64 codegen speedups & preserved rejected experiments (2026-11-25)](bench/results/2026-11-25/wasm64-codegen/README.md)
- [Direct Wasm64 Blot2 (`cb1e9e15`) on pure-Rust `wtime` — 18/18 bit-exact (2026-11-25)](bench/results/2026-11-25/blot2-wtime-wasm64/README.md)
- [Release `v2026.4-3` head-to-head vs `v2026.4-2` & upstream C++ Goose (2026-11-25)](bench/results/2026-11-25/release-v2026.4-3/README.md)
- [Blot2 lifetime checker algorithmic redesign — 7 rounds & ablations (2026-11-25)](bench/results/2026-11-25/blot2-lifetime-algo/README.md)
- [Release `v2026.4-2` head-to-head vs `v2026.4-1` & upstream C++ Goose (2026-11-24)](bench/results/2026-11-24/release-v2026.4-2/README.md)
- [Release `v2026.4-1` head-to-head vs upstream C++ Goose (2026-11-24)](bench/results/2026-11-24/release-v2026.4-1/README.md)
- [Blot2 class-keyed lifetime checker speedups (2026-11-24)](bench/results/2026-11-24/blot2-lifetime-speed/README.md)
- [Blot2 `l.alts` compaction & default-2 GiB `6ad5fbb` native build (2026-11-24)](bench/results/2026-11-24/blot2-alts-compaction-and-6ad5fbb/README.md)
- [C-host library interface & native Blot2 `cb1e9e15` build (2026-11-24)](bench/results/2026-11-24/blot2-chost-and-native-build/README.md)
- [Wasm compaction, dead mark elimination & `wtime-aot` evaluation (2026-11-23)](bench/results/2026-11-23/wasm-peephole-wtime-aot-and-refresh/README.md)
- [Native C codegen gap closed vs upstream C++ Goose (2026-11-23)](bench/results/2026-11-23/native-c-codegen-gap/README.md)

</details>
