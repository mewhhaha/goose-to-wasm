# `goosew` (`1926dd6`) vs Upstream Goose `v2026.5` Benchmarks (`2026-12-07`)

Pinned head-to-head comparison of **`goose-to-wasm` (`HEAD` `1926dd6`, unprofiled Clang-23 `-O2`, following `v2026.5-2` + `-O2` inlining & runtime parity `63e6900`/`0f2f1ad` + `11,491/11,491` `forced0` class-lifetime parity `1926dd6`)** against the official upstream **`goose v2026.5`** Linux x64 release (`runtime e5a0f153665a`) across everyday dev builds (Direct Wasm, zero-Clang `wtime-aot x64` native ELF, and Clang C), production `-O2` runtime kernels, and large real-world Goose codebases (**`selfhost/`** `76.7k` LOC and frozen **`squid-lang`** `HEAD` `c5f37457` `169.7k` LOC).

## Pinned Environment, Sources & Tools

| Item | Identity |
|---|---|
| Host | `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (AMD Ryzen 7 7800X3D, 8C/16T) |
| Upstream C++ Goose | Official `v2026.5` Linux x64 release (`goose v2026.5 (runtime e5a0f153665a)`, binary SHA-256 `5b70aa8b6304ce4625af89f3038a5b1e85007dd284de13238ae2bae6d1d48b59`, `GOOSE_CC=clang`, pre-warmed `GOOSE_HOME` runtime object before timing) |
| `goosew` (unprofiled) | Verified fixed-point `scripts/bootstrap.py --verify` build of `1926dd68ff676e2d39fab5ca153883a50748ffce` (`clang -std=gnu11 -O2 -fno-strict-aliasing -ffp-contract=off`, unprofiled), binary SHA-256 `53c2a912b835d5ac462322ea6b0f0e47bc36d44e7d8b19f7a42152775b80d519` |
| C compiler & Wasm engines | `clang version 23.1.5`, `wasmtime 50.0.1` (Python `.cwasm`), `wtime-aot` (SHA-256 `ed673fc07174bb52309c9ae42e76782dbafb92f3af4ff40bbbc71573ea881036`) |
| Large codebases | Frozen `git archive` of `selfhost/` at `1926dd68ff67` (`76,738` LOC, passes plain upstream Goose `v2026.5` end-to-end with `rc=0`) and frozen read-only `../squid-lang` archive at `c5f37457dea9bd23033fd8d1773d32b3ebf9597a` (`169,676` LOC) |
| Host load transparency | Suite 1–2 (`dev_and_runtime.json`, CPU 7): `loadavg 3.99 → 3.59` (5 alternating rounds). Suite 3 (`large_codebases.json`): `loadavg 2.48 → 5.87` (3 rounds each, 5 rounds `--watch`); Suite 3D records kernel `os.wait4` CPU time (`user + sys`) alongside wall time so single-core comparisons remain unaffected by scheduling variance. |

---

## Headline — Self-Compiling the `76.7k`-LOC Compiler (`selfhost/main.goose` at `-O2`)

![Self-compiling the 77k-LOC compiler (-O2): 66× faster native ELF · 131× faster Wasm](readme_overview.svg)

Compiling the exact same frozen `selfhost/main.goose` (`1926dd68ff67`, `76,738` LOC) end-to-end at `-O2` (3-round medians, unprofiled `goosew`, pre-warmed Clang runtime objects for both C paths; every resulting native compiler verified `--version` and 100% SHA-256 bit-exact output):

| Pipeline (`selfhost/main.goose`, `76.7k` LOC, `-O2`) | End-to-end wall | Speedup vs upstream | Output & verification |
|---|---:|---:|---|
| `goosew` · **Direct Wasm64** (`--jobs 8`, unprofiled) | **`0.545 s`** | **`131.1×`** | `8.91 MB` Wasm64 (`--wasm-max-pages 262144`, `--jobs 1 == --jobs 8` SHA-256 bit-exact) |
| `goosew` · **`wtime-aot x64`** (zero-Clang native ELF) | **`1.089 s`** | **`65.6×`** | `18.13 MB` standalone static ELF (`0.545 s` Wasm64 + `0.544 s` AOT; verified bit-exact `sorting.wasm`) |
| `goosew` · **Split Clang 23** (8 units, cached runtime `.o`) | **`8.512 s`** | **`8.4×`** | `0.580 s` C emit + `7.932 s` 8u Clang/link; verified bit-identical `selfhost` Wasm64 |
| Upstream Goose `v2026.5` · **native Clang 23** (warm runtime) | **`71.442 s`** | `1.0×` | `4.65 MB` ELF (`37.075 s` C emit + `~34.37 s` monolithic Clang; `rc=0`, verified bit-identical `selfhost` Wasm64) |

---

## Suite 1 — Everyday Dev Loop (`8` Examples at `-O2`, CPU 7, 5 Alternating Rounds)

![Everyday dev loop: goosew wtime-aot x64 native ELF and Direct Wasm vs upstream Goose v2026.5](everyday_dev_loop.svg)

Median `-O2` build time across the 8 examples:
- **`4.77 ms`** with `goosew` **Direct Wasm** (unprofiled) — **`18.9×` faster** than upstream (`90.38 ms`).
- **`14.96 ms`** with `goosew` + **`wtime-aot x64`** (standalone zero-Clang Linux static ELF) — **`6.0×` faster native-to-native** (`5.3×–7.9×`).
- For transparency, `goosew --target c` + cached-runtime Clang on these small single-file programs is `81.9 ms` median at `-O0` (`68.8–122.6 ms`) and `177.6 ms` median at `-O2` (`81.3–402.0 ms`), whereas on large codebases `goosew`'s `18×–67×` faster checker and split `G_UNITS` Clang builds win decisively (Suite 3).

All native executables (`upstream`, `wtime-aot x64`, and `goosew` Clang `-O0`/`-O2`) matched `examples/expected/*.out` byte-for-byte.

| Program | `goosew` `--check` | Upstream `v2026.5` `check` | `goosew` Wasm `-O2` | `goosew` + `wtime-aot x64` | `goosew` + Clang `-O0` | `goosew` + Clang `-O2` | Upstream `v2026.5` `build -O2` | Native ELF Speedup | Direct Wasm Speedup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `squares` | `2.85 ms` | `2.48 ms` | **`2.90 ms`** | **`6.94 ms`** | `68.8 ms` | `81.3 ms` | `54.9 ms` | **7.9×** | **18.9×** |
| `sieve` | `4.55 ms` | `8.43 ms` | **`4.52 ms`** | **`10.71 ms`** | `78.9 ms` | `138.1 ms` | `78.0 ms` | **7.3×** | **17.2×** |
| `sudoku` | `4.62 ms` | `9.41 ms` | **`4.67 ms`** | **`11.00 ms`** | `79.1 ms` | `130.0 ms` | `79.2 ms` | **7.2×** | **16.9×** |
| `vm` | `4.75 ms` | `9.15 ms` | **`4.87 ms`** | **`14.61 ms`** | `84.2 ms` | `174.9 ms` | `85.3 ms` | **5.8×** | **17.5×** |
| `life` | `4.47 ms` | `11.28 ms` | **`4.90 ms`** | **`15.30 ms`** | `79.5 ms` | `180.3 ms` | `104.8 ms` | **6.8×** | **21.4×** |
| `tour` | `4.23 ms` | `4.07 ms` | **`4.50 ms`** | **`17.88 ms`** | `95.4 ms` | `239.2 ms` | `95.5 ms` | **5.3×** | **21.2×** |
| `maze` | `5.00 ms` | `16.75 ms` | **`5.67 ms`** | **`17.84 ms`** | `85.3 ms` | `198.8 ms` | `117.5 ms` | **6.6×** | **20.7×** |
| `sorting` | `8.88 ms` | `28.93 ms` | **`11.32 ms`** | **`32.08 ms`** | `122.6 ms` | `402.0 ms` | `189.1 ms` | **5.9×** | **16.7×** |
| **Median** | `4.59 ms` | `9.28 ms` | **`4.77 ms`** | **`14.96 ms`** | `81.9 ms` | `177.6 ms` | `90.4 ms` | **6.0×** | **18.9×** |

Raw data: [`dev_and_runtime.json`](dev_and_runtime.json) · Script: [`measure_dev_and_runtime.py`](measure_dev_and_runtime.py)

---

## Suite 2 — Production Runtime Speed (`6` Kernels at `-O2`, CPU 7, 5 Alternating Rounds)

![Example program runtime at -O2: goosew vs upstream Goose v2026.5](runtime_examples.svg)

![Mandelbrot 2048x2048 runtime at -O2: goosew vs upstream Goose v2026.5](runtime_mandelbrot.svg)

All native binaries compiled with `clang 23.1.5 -O2` (single-TU `goosew --target c -O2` and upstream `goose v2026.5` `build --cc clang -O2` / `--standalone`). Every engine verified 100% bit-exact (`examples/expected/*.out` and strict IEEE-754 Mandelbrot checksum `1038538536`).

Following `63e6900` (native codegen & BCE wins) and `0f2f1ad` (heuristic inlining wrapper-node cost fix), **`goosew` Native Clang `-O2` closed the `sorting` (`44.80 → 37.50 ms`) and `life` (`4.42 → 2.50 ms`, `-43.4%`; Wasmtime `12.29 → 6.50 ms`, `-47.1%`) gaps to within `0.5%–6.7%` of upstream Goose `v2026.5` across all 6 kernels**, while zero-Clang `wtime-aot x64` continues to beat **both** native Clang `-O2` binaries on **4 of 6** kernels (`sorting`, `sieve`, `maze`, and `mandelbrot`):

| Benchmark | Upstream `v2026.5` Native `-O2` | `goosew` Native `-O2` | `goosew` `wtime-aot x64` (zero-Clang) | `goosew` Wasmtime (`.cwasm`)\* |
|---|---:|---:|---:|---:|
| `sorting` | `37.07 ms` | `37.50 ms` (`+1.2%`) | **`35.88 ms`** | `47.82 ms` |
| `life` | **`2.41 ms`** | `2.50 ms` (`+3.7%`) | `2.94 ms` | `6.50 ms` |
| `sudoku` | **`3.45 ms`** | `3.68 ms` (`+6.7%`) | `4.06 ms` | `4.06 ms` |
| `sieve` | `1.80 ms` | `1.86 ms` (`+3.3%`) | **`1.55 ms`** | **`1.33 ms`** |
| `maze` | `1.59 ms` | `1.66 ms` (`+4.4%`) | **`1.36 ms`** | **`1.29 ms`** |
| `mandelbrot` (`2048×2048`, kernel clock) | `2.729 s` | `2.743 s` (`+0.5%`) | **`2.462 s`** | **`2.001 s`** |

*\*Wasmtime `.cwasm` runs in-process; the other three columns measure whole-process ELF wall time (except `mandelbrot`, which reports its in-program monotonic kernel clock across all four engines).*

---

## Suite 3 — Large Codebases: `selfhost` (`76.7k` LOC) & `squid-lang` (`169.7k` LOC)

![Large real-world Goose codebases: selfhost and squid-lang](large_codebases.svg)

### 3A. Resident `--watch` Incremental Rebuilds (`-O0`, `--jobs 8`, Direct Wasm64, 5 Rounds, 100% Bit-Exact)

Every round edits a real source file (`selfhost/driver.goose` or `squid-lang/compiler-goose/src/compile.goose`) using atomic temp-file replacement and verifies round-0 output SHA-256 against a cold one-shot compile (`life_cache_hit: true` on all edits).

| Project (unprofiled `goosew`) | Scalar edit median (min) | Structural edit median (min) | Reused modules / typed / Wasm bodies |
|---|---:|---:|---:|
| `selfhost` (`76.7k` LOC, `1926dd68ff67`) | **`118.7 ms`** (`112.1 ms`) | **`114.6 ms`** (`110.7 ms`) | `26` / `2,410` / `2,347` |
| `squid-lang` (`169.7k` LOC, `c5f37457dea9`) | **`371.9 ms`** (`364.4 ms`) | **`365.6 ms`** (`357.7 ms`) | `175` / `8,622` / `8,542` |

### 3B. Cold One-Shot Emits (`--jobs 8`, 3 Rounds, Unprofiled, `--jobs 1 == --jobs 8` Bit-Exact Verified)

| Workload | `goosew` (`--jobs 8`) | Output size | Bit-exact `--jobs 1 == --jobs 8` |
|---|---:|---:|---|
| `selfhost` (`76.7k` LOC) Wasm64 `-O0` (`--wasm-max-pages 262144`) | **`0.475 s`** | `5.49 MB` | — |
| `selfhost` (`76.7k` LOC) Wasm64 `-O2` (`--wasm-max-pages 262144`) | **`0.545 s`** | `8.91 MB` | Verified SHA-256 |
| `selfhost` (`76.7k` LOC) C emit `-O0` | **`0.496 s`** | `32.68 MB` | — |
| `selfhost` (`76.7k` LOC) C emit `-O2` | **`0.580 s`** | `50.17 MB` | Verified SHA-256 |
| `squid-lang` (`169.7k` LOC) Wasm64 `-O0` (`--library --reachable-program`) | **`1.971 s`** | `13.63 MB` | Verified SHA-256 |
| `squid-lang` (`169.7k` LOC) C emit `-O0` (`--header`) | **`2.035 s`** | `85.27 MB` | — |
| `squid-lang` (`169.7k` LOC) C emit `-O2` (`--header`) | **`2.183 s`** | `120.61 MB` | Verified SHA-256 |

### 3C. Large-Codebase Native Binary Builds (Zero-Clang `wtime-aot`, Split `clang-23` & Upstream Goose `v2026.5`, 3 Rounds)

- **Zero-Clang `wtime-aot` standalone static ELFs on `selfhost` (`76.7k` LOC, `--jobs 8`):**
  - `x64 -O0`: `0.475 s` Wasm64 + `0.330 s` `wtime-aot` = **`0.805 s`** end-to-end (`11.90 MB` static ELF, verified `--version`).
  - `x64 -O2`: `0.545 s` Wasm64 + `0.544 s` `wtime-aot` = **`1.089 s`** end-to-end (`18.13 MB` static ELF, verified `--version` and bit-exact `sorting.wasm` compilation — **`65.6×` faster** than upstream `v2026.5` native build).
  - `aarch64 -O0`: `0.475 s` Wasm64 + `0.261 s` `wtime-aot` = **`0.736 s`** end-to-end (`11.94 MB` static ELF).
- **Downstream `clang-23` C builds (split `G_UNITS` vs monolithic single-TU & upstream Goose `v2026.5`):**

| Configuration | Compile wall | Link wall | Total wall | End-to-end (emit + cc) | CPU time | Notes |
|---|---:|---:|---:|---:|---:|---|
| `selfhost` (`76.7k` LOC) `-O0`, **8 split units** | `1.051 s` | `0.054 s` | **`1.104 s`** | **`1.600 s`** | `7.32 s` | **`4.9×`** faster Clang step than 1u monolithic (cached runtime `.o`) |
| `selfhost` (`76.7k` LOC) `-O0`, monolithic 1 unit | `5.379 s` | — | `5.379 s` | `5.875 s` | `5.35 s` | Single-TU compile + link baseline |
| `selfhost` (`76.7k` LOC) `-O2`, **8 split units** | `7.880 s` | `0.052 s` | **`7.932 s`** | **`8.512 s`** | `53.14 s` | **`8.4×`** faster e2e than upstream; verified bit-exact `selfhost` Wasm64 |
| `selfhost` (`76.7k` LOC) `-O2`, **Upstream `v2026.5` `build`** | `37.075 s` C emit | `~34.37 s` Clang | — | **`71.442 s`** | `69.83 s` | `4.65 MB` ELF (`26.12 MB` C, warm runtime); verified bit-exact `selfhost` Wasm64 |
| `squid-lang` (`169.7k` LOC) `-O0`, **16 split units** | `3.349 s` | — | **`3.349 s`** | — | `42.13 s` | `--header` C library units (`8u`: `3.314 s`) |
| `squid-lang` (`169.7k` LOC) `-O2`, **16 split units** | `14.795 s` | — | **`14.795 s`** | — | `179.40 s` | `--header` C library units (`8u`: `20.569 s`) |

### 3D. Paired Check Comparison vs Upstream Goose `v2026.5` (`os.wait4` CPU & Wall Time)

| Workload & compiler | Median wall | Median `wait4` CPU | Peak RSS | Single-core CPU speedup | Exit / notes |
|---|---:|---:|---:|---:|---|
| `selfhost` (`76.7k` LOC) — `goosew` `--jobs 8` (unprof) | **`0.561 s`** | `0.911 s` | `413 MB` | — | `rc=0` |
| `selfhost` (`76.7k` LOC) — `goosew` `--jobs 1` (unprof) | `0.557 s` | **`0.550 s`** | **`298 MB`** | **`67.3×`** (`2.1×` less RAM) | `rc=0` |
| `selfhost` (`76.7k` LOC) — Upstream Goose `v2026.5` `check` | `37.249 s` | `36.994 s` | `613 MB` | `1.0×` | **`rc=0`** (full clean check!) |
| `squid-lang` (`169.7k` LOC) — `goosew` `--jobs 8` (unprof) | **`2.087 s`** | `2.922 s` | `1,429 MB` | — | `rc=0` |
| `squid-lang` (`169.7k` LOC) — `goosew` `--jobs 1` (unprof) | `2.142 s` | **`2.133 s`** | **`1,078 MB`** | **`18.0×`** (`1.9×` less RAM) | `rc=0` |
| `squid-lang` (`169.7k` LOC) — Upstream Goose `v2026.5` `check` | `38.859 s` | `38.288 s` | `2,074 MB` | `1.0×` | `rc=1` (stops after lifetime check on `parse/parser.goose:2794` §7.8) |

Raw data: [`large_codebases.json`](large_codebases.json) · Script: [`measure_large_codebases.py`](measure_large_codebases.py) · Chart generator: [`plot.py`](plot.py)

## Reproduce

```sh
.venv/bin/python bench/results/2026-12-07/v2026.5-benchmarks/measure_dev_and_runtime.py < /dev/null
python3 bench/results/2026-12-07/v2026.5-benchmarks/measure_large_codebases.py < /dev/null
python3 bench/results/2026-12-07/v2026.5-benchmarks/plot.py < /dev/null
```
