# `goosew v2026.5-2` vs Upstream Goose `v2026.5` Benchmarks (`2026-12-06`)

Pinned head-to-head comparison of **`goose-to-wasm v2026.5-2`** against the official upstream **`goose v2026.5`** Linux x64 release (`runtime e5a0f153665a`) across everyday dev builds (Direct Wasm, zero-Clang `wtime-aot x64` native ELF, and Clang C), production runtime kernels, and large real-world Goose codebases (**`selfhost/`** `76.1k` LOC and frozen **`squid-lang`** `148.2k` LOC).

## Pinned Environment, Sources & Tools

| Item | Identity |
|---|---|
| Host | `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (AMD Ryzen 7 7800X3D, 8C/16T) |
| Upstream C++ Goose | Official `v2026.5` Linux x64 release (`goose v2026.5 (runtime e5a0f153665a)`, verified against release `SHA256SUMS`, binary SHA-256 `5b70aa8b6304ce4625af89f3038a5b1e85007dd284de13238ae2bae6d1d48b59`, `GOOSE_CC=clang`, pre-warmed `GOOSE_HOME` runtime object before timing) |
| `goosew v2026.5-2` (unprofiled) | Single-TU `clang -std=gnu11 -O2 -fno-strict-aliasing -ffp-contract=off` from frozen Snapshot 87 `bootstrap/seed.c.gz` (`c_sha256` `e6d29dab02ca…`), binary SHA-256 `e8bcb0101bd28a1c313f3ee91f393429eef1374ea4a6b10d319bb01c84666d96` |
| `goosew v2026.5-2` (PGO\*) | Verified Snapshot 87 Clang-23 PGO release binary, SHA-256 `403c39e6a275aba2f3e3752df81bbd56a50e550fda3d880f21670a997ae2c4b9` (labeled `*`) |
| C compiler & Wasm engines | `clang version 23.1.5`, `wasmtime 50.0.1` (Python `.cwasm`), `wtime-aot` (SHA-256 `ed673fc07174bb52309c9ae42e76782dbafb92f3af4ff40bbbc71573ea881036`) |
| Large codebases | Frozen `git archive` of `selfhost/` at `8396dec9f545` (`76,068` LOC) and frozen read-only `../squid-lang` archive at `85cd9607addddad37e6ca4f86b1c8141aa6167d9` (`148,188` LOC) |
| Host load transparency | Suite 1–2 (`dev_and_runtime.json`, CPU 7): `loadavg 2.94 → 5.31` (5 alternating rounds). Suite 3 (`large_codebases.json`): `loadavg 4.78 → 21.62` (reflecting 16-unit parallel Clang compilation in Suite 3C); Suite 3D records kernel `os.wait4` CPU time (`user + sys`) alongside wall time so single-core comparisons remain unaffected by scheduling variance. |

---

## Suite 1 — Everyday Dev Loop (`8` Examples at `-O2`, CPU 7, 5 Alternating Rounds)

![18.6× faster Direct Wasm · 5.8× faster native ELF on eight Goose examples](readme_overview.svg)

![Everyday dev loop: goosew v2026.5-2 wtime-aot x64 native ELF and Direct Wasm vs upstream Goose v2026.5](everyday_dev_loop.svg)

Median `-O2` build time across the 8 examples:
- **`4.49 ms`** with `goosew v2026.5-2` **Direct Wasm** (unprofiled; `4.59 ms` PGO\*) — **`18.6×` faster** than upstream (`83.6 ms`).
- **`14.3 ms`** with `goosew v2026.5-2` + **`wtime-aot x64`** (standalone zero-Clang Linux static ELF) — **`5.8×` faster native-to-native** (`5.4×–8.5×`).
- For transparency, `goosew --target c` + cached-runtime Clang on these small single-file programs is `85.4 ms` median at `-O0` (`66.3–117.2 ms`) and `169.5 ms` median at `-O2` (`81.1–389.8 ms`), because `goosew`'s C program unit pulls in runtime/storage headers and larger lowered functions — whereas on large codebases, `goosew`'s `24×–30×` faster checker and split `G_UNITS` Clang builds win decisively (Suite 3).

Every unprofiled and PGO `.wasm` output was verified byte-identical, and all native executables (`upstream`, `wtime-aot x64`, and `goosew` Clang `-O0`/`-O2`) matched `examples/expected/*.out` byte-for-byte.

| Program | `goosew` `--check` | Upstream `v2026.5` `check` | `goosew` Wasm `-O2` | `goosew` PGO\* Wasm `-O2` | `goosew` + `wtime-aot x64` | `goosew` + Clang `-O0` | `goosew` + Clang `-O2` | Upstream `v2026.5` `build -O2` | Native ELF Speedup | Direct Wasm Speedup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `squares` | `2.61 ms` | `2.39 ms` | **`2.62 ms`** | `2.68 ms` | **`6.22 ms`** | `66.3 ms` | `81.1 ms` | `53.1 ms` | **8.5×** | **20.3×** |
| `sieve` | `4.32 ms` | `8.57 ms` | **`4.35 ms`** | `4.37 ms` | **`10.34 ms`** | `79.9 ms` | `137.2 ms` | `80.4 ms` | **7.8×** | **18.5×** |
| `sudoku` | `4.34 ms` | `9.19 ms` | **`4.45 ms`** | `4.41 ms` | **`10.54 ms`** | `80.6 ms` | `130.7 ms` | `78.2 ms` | **7.4×** | **17.6×** |
| `vm` | `4.45 ms` | `9.23 ms` | **`4.85 ms`** | `4.80 ms` | **`14.31 ms`** | `85.7 ms` | `175.3 ms` | `83.4 ms` | **5.8×** | **17.2×** |
| `life` | `4.22 ms` | `11.91 ms` | **`4.54 ms`** | `4.77 ms` | **`14.34 ms`** | `85.0 ms` | `163.8 ms` | `107.2 ms` | **7.5×** | **23.6×** |
| `tour` | `3.82 ms` | `3.41 ms` | **`4.17 ms`** | `4.27 ms` | **`15.61 ms`** | `88.0 ms` | `224.6 ms` | `83.7 ms` | **5.4×** | **20.0×** |
| `maze` | `4.69 ms` | `11.64 ms` | **`5.33 ms`** | `5.34 ms` | **`15.74 ms`** | `86.8 ms` | `190.9 ms` | `110.7 ms` | **7.0×** | **20.8×** |
| `sorting` | `8.77 ms` | `27.52 ms` | **`10.47 ms`** | `10.30 ms` | **`28.96 ms`** | `117.2 ms` | `389.8 ms` | `183.8 ms` | **6.3×** | **17.6×** |
| **Median** | `4.33 ms` | `9.21 ms` | **`4.49 ms`** | `4.59 ms` | **`14.33 ms`** | `85.4 ms` | `169.5 ms` | `83.6 ms` | **5.8×** | **18.6×** |

Raw data: [`dev_and_runtime.json`](dev_and_runtime.json) · Script: [`measure_dev_and_runtime.py`](measure_dev_and_runtime.py)

---

## Suite 2 — Production Runtime Speed (`6` Kernels at `-O2`, CPU 7, 5 Alternating Rounds)

![Compiled program runtime at -O2: goosew v2026.5-2 vs upstream Goose v2026.5](runtime_speed.svg)

All native binaries compiled with `clang 23.1.5 -O2` (single-TU `goosew --target c -O2` and upstream `goose v2026.5` `build --cc clang -O2` / `--standalone`). Every engine verified 100% bit-exact (`examples/expected/*.out` and strict IEEE-754 Mandelbrot checksum `1038538536`). Zero-Clang `wtime-aot x64` beats **both** native Clang `-O2` binaries on **4 of 6** kernels (`sorting`, `sieve`, `maze`, and `mandelbrot`).

| Benchmark | Upstream `v2026.5` Native `-O2` | `goosew v2026.5-2` Native `-O2` | `goosew` `wtime-aot x64` (zero-Clang) | `goosew` Wasmtime (`.cwasm`)\* |
|---|---:|---:|---:|---:|
| `sorting` | `37.58 ms` | `44.80 ms` | **`36.97 ms`** | `48.03 ms` |
| `life` | **`2.38 ms`** | `4.42 ms` | `3.21 ms` | `12.29 ms` |
| `sudoku` | **`3.45 ms`** | `3.78 ms` | `4.27 ms` | `4.92 ms` |
| `sieve` | `1.75 ms` | `1.82 ms` | **`1.54 ms`** | **`1.34 ms`** |
| `maze` | `1.59 ms` | `1.66 ms` | **`1.38 ms`** | **`1.36 ms`** |
| `mandelbrot` (`2048×2048`, kernel clock) | `2.700 s` | `2.707 s` | **`2.456 s`** | **`2.009 s`** |

*\*Wasmtime `.cwasm` runs in-process; the other three columns measure whole-process ELF wall time (except `mandelbrot`, which reports its in-program monotonic kernel clock across all four engines).*

---

## Suite 3 — Large Codebases: `selfhost` (`76.1k` LOC) & `squid-lang` (`148.2k` LOC)

![Large real-world Goose codebases: selfhost and squid-lang](large_codebases.svg)

### 3A. Resident `--watch` Incremental Rebuilds (`-O0`, `--jobs 8`, Direct Wasm64, 5 Rounds, 100% Bit-Exact)

Every round edits a real source file (`selfhost/driver.goose` or `squid-lang/compiler-goose/src/compile.goose`) and verifies round-0 output SHA-256 against a cold one-shot compile (`life_cache_hit: true` on all edits).

| Project & binary | Scalar edit median (min) | Structural edit median (min) | Reused modules / typed / Wasm bodies |
|---|---:|---:|---:|
| `selfhost` (`76.1k` LOC, unprofiled) | **`114.5 ms`** (`113.3 ms`) | **`120.0 ms`** (`117.8 ms`) | `26` / `2,385` / `2,385` |
| `selfhost` (`76.1k` LOC, PGO\*) | `187.8 ms` (`166.7 ms`) | `190.7 ms` (`156.0 ms`) | `26` / `2,385` / `2,385` |
| `squid-lang` (`148.2k` LOC, unprofiled) | `466.3 ms` (`344.1 ms`) | `557.9 ms` (`403.9 ms`) | `172` / `8,303` / `8,227` |
| `squid-lang` (`148.2k` LOC, PGO\*) | **`375.9 ms`** (`338.4 ms`) | **`375.5 ms`** (`334.1 ms`) | `172` / `8,303` / `8,227` |

### 3B. Cold One-Shot Emits (`--jobs 8`, 3 Alternating Rounds, 100% SHA-256 Bit-Exact)

| Workload | Unprofiled `v2026.5-2` | PGO\* `v2026.5-2` | Output size |
|---|---:|---:|---:|
| `selfhost` (`76.1k` LOC) Wasm64 `-O0` | **`0.460 s`** | **`0.448 s`** | `5.44 MB` |
| `selfhost` (`76.1k` LOC) Wasm64 `-O2` | **`0.525 s`** | **`0.507 s`** | `8.48 MB` |
| `selfhost` (`76.1k` LOC) C emit `-O0` | **`0.520 s`** | **`0.487 s`** | `32.45 MB` |
| `selfhost` (`76.1k` LOC) C emit `-O2` | **`0.570 s`** | **`0.525 s`** | `47.66 MB` |
| `squid-lang` (`148.2k` LOC) C emit `-O0` (`--header`) | **`1.919 s`** | **`1.931 s`** | `77.76 MB` |
| `squid-lang` (`148.2k` LOC) C emit `-O2` (`--header`) | **`2.169 s`** | **`2.053 s`** | `97.84 MB` |

### 3C. Large-Codebase Native Binary Builds (Zero-Clang `wtime-aot` & Split `clang-23`, 3 Rounds)

- **Zero-Clang `wtime-aot` standalone static ELFs on `selfhost` (`76.1k` LOC, `--jobs 8`):**
  - `x64 -O0`: `0.460 s` Wasm64 + `0.357 s` `wtime-aot` = **`0.817 s`** end-to-end (`0.805 s` PGO\*, `11.79 MB` static ELF, verified `--version`).
  - `x64 -O2`: `0.525 s` Wasm64 + `0.549 s` `wtime-aot` = **`1.074 s`** end-to-end (`1.056 s` PGO\*, `17.25 MB` static ELF, verified `--version`).
  - `aarch64 -O0`: `0.460 s` Wasm64 + `0.308 s` `wtime-aot` = **`0.768 s`** end-to-end (`0.756 s` PGO\*, `11.82 MB` static ELF). *(Note: `aarch64 -O2` currently exceeds `wtime-aot`'s 16 MiB liveness cap on one heavily inlined `selfhost` function.)*
- **Downstream `clang-23` C builds (split `G_UNITS` vs monolithic single-TU):**

| Configuration | Compile wall | Link wall | Total wall | CPU time | Notes |
|---|---:|---:|---:|---:|---|
| `selfhost` (`76.1k` LOC) `-O0`, **8 split units** | `1.369 s` | `0.053 s` | **`1.421 s`** | `9.37 s` | **`3.94×`** faster than 1u monolithic (cached runtime `.o`) |
| `selfhost` (`76.1k` LOC) `-O0`, monolithic 1 unit | `5.598 s` | — | `5.598 s` | `5.46 s` | Single-TU compile + link baseline |
| `selfhost` (`76.1k` LOC) `-O2`, **8 split units** | `8.190 s` | `0.050 s` | **`8.241 s`** | `55.45 s` | Cached runtime `.o`, verified `--version` |
| `squid-lang` (`148.2k` LOC) `-O0`, **16 split units** | `3.229 s` | — | **`3.229 s`** | `38.89 s` | `--header` C library units (`8u`: `3.270 s`) |
| `squid-lang` (`148.2k` LOC) `-O2`, **16 split units** | `14.608 s` | — | **`14.608 s`** | `154.28 s` | `--header` C library units (`8u`: `21.548 s`) |

### 3D. Paired Check Comparison vs Upstream Goose `v2026.5` (`os.wait4` CPU & Wall Time)

| Workload & compiler | Median wall | Median `wait4` CPU | Peak RSS | Single-core CPU speedup | Exit / notes |
|---|---:|---:|---:|---:|---|
| `selfhost` (`76.1k` LOC) — `goosew v2026.5-2` `--jobs 8` (unprof / PGO\*) | **`0.510 s`** / **`0.419 s`** | `0.817 s` / `0.745 s` | `412 MB` / `408 MB` | — | `rc=0` |
| `selfhost` (`76.1k` LOC) — `goosew v2026.5-2` `--jobs 1` (unprof) | `0.505 s` | **`0.502 s`** | **`302 MB`** | **`24.2×`** (`2.8×` less RAM) | `rc=0` |
| `selfhost` (`76.1k` LOC) — Upstream Goose `v2026.5` `check` | `12.324 s` | `12.126 s` | `850 MB` | `1.0×` | `rc=1` (stops after lifetime check on 2 `selfhost`-internal diagnostics) |
| `squid-lang` (`148.2k` LOC) — `goosew v2026.5-2` `--jobs 8` (unprof / PGO\*) | **`1.751 s`** / **`1.675 s`** | `2.529 s` / `2.522 s` | `1,362 MB` / `1,356 MB` | — | `rc=0` |
| `squid-lang` (`148.2k` LOC) — `goosew v2026.5-2` `--jobs 1` (unprof) | `1.857 s` | **`1.851 s`** | **`993 MB`** | **`30.4×`** (`2.1×` less RAM) | `rc=0` |
| `squid-lang` (`148.2k` LOC) — Upstream Goose `v2026.5` `check` | `64.825 s` | `56.278 s` | `2,094 MB` | `1.0×` | `rc=1` (stops after lifetime check on `parse/symbols.goose:172` §9.2) |

Raw data: [`large_codebases.json`](large_codebases.json) · Script: [`measure_large_codebases.py`](measure_large_codebases.py) · Chart generator: [`plot.py`](plot.py)

## Reproduce

```sh
.venv/bin/python bench/results/2026-12-06/v2026.5-benchmarks/measure_dev_and_runtime.py < /dev/null
python3 bench/results/2026-12-06/v2026.5-benchmarks/measure_large_codebases.py < /dev/null
python3 bench/results/2026-12-06/v2026.5-benchmarks/plot.py < /dev/null
```
