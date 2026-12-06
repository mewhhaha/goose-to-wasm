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
| Large codebases | Frozen `git archive` of `selfhost/` at `8e163bafb308` (`76,179` LOC, passes plain upstream Goose `v2026.5` end-to-end with `rc=0`) and frozen read-only `../squid-lang` archive at `85cd9607addddad37e6ca4f86b1c8141aa6167d9` (`148,188` LOC) |
| Host load transparency | Suite 1–2 (`dev_and_runtime.json`, CPU 7): `loadavg 2.94 → 5.31` (5 alternating rounds). Suite 3 (`large_codebases.json`): `loadavg 2.73 → 5.60` (3 rounds each); Suite 3D records kernel `os.wait4` CPU time (`user + sys`) alongside wall time so single-core comparisons remain unaffected by scheduling variance. |

---

## Headline — Self-Compiling the `76.2k`-LOC Compiler (`selfhost/main.goose` at `-O2`)

![Self-compiling the 76k-LOC compiler (-O2): 64× faster native ELF · 115× faster Wasm](readme_overview.svg)

Compiling the exact same frozen `selfhost/main.goose` (`8e163bafb308`, `76,179` LOC) end-to-end at `-O2` (3-round medians, pre-warmed Clang runtime objects for both C paths; every resulting native compiler verified `--version` and 100% SHA-256 bit-exact output):

| Pipeline (`selfhost/main.goose`, `76.2k` LOC, `-O2`) | End-to-end wall | Speedup vs upstream | Output & verification |
|---|---:|---:|---|
| `goosew v2026.5-2` · **Direct Wasm64** (`--jobs 8`) | **`0.643 s`** (`0.604 s*`) | **`114.7×`** (`122.1×*`) | `8.50 MB` Wasm64 (`--wasm-max-pages 262144`, bit-exact unprof/PGO) |
| `goosew v2026.5-2` · **`wtime-aot x64`** (zero-Clang native ELF) | **`1.156 s`** (`1.117 s*`) | **`63.8×`** (`66.0×*`) | `17.30 MB` standalone static ELF (`0.643 s` Wasm64 + `0.513 s` AOT; verified bit-exact `sorting.wasm`) |
| `goosew v2026.5-2` · **Split Clang 23** (8 units, cached runtime `.o`) | **`10.123 s`** (`10.095 s*`) | **`7.3×`** | `0.650 s` C emit + `9.473 s` 8u Clang/link; verified bit-identical `selfhost` Wasm64 |
| Upstream Goose `v2026.5` · **native Clang 23** (warm runtime) | **`73.745 s`** | `1.0×` | `4.63 MB` ELF (`38.522 s` C emit + `~35.22 s` monolithic Clang; `rc=0`, verified bit-identical `selfhost` Wasm64) |

---

## Suite 1 — Everyday Dev Loop (`8` Examples at `-O2`, CPU 7, 5 Alternating Rounds)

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

## Suite 3 — Large Codebases: `selfhost` (`76.2k` LOC) & `squid-lang` (`148.2k` LOC)

![Large real-world Goose codebases: selfhost and squid-lang](large_codebases.svg)

### 3A. Resident `--watch` Incremental Rebuilds (`-O0`, `--jobs 8`, Direct Wasm64, 5 Rounds, 100% Bit-Exact)

Every round edits a real source file (`selfhost/driver.goose` or `squid-lang/compiler-goose/src/compile.goose`) using atomic temp-file replacement and verifies round-0 output SHA-256 against a cold one-shot compile (`life_cache_hit: true` on all edits).

| Project & binary | Scalar edit median (min) | Structural edit median (min) | Reused modules / typed / Wasm bodies |
|---|---:|---:|---:|
| `selfhost` (`76.2k` LOC, unprofiled) | **`128.2 ms`** (`122.6 ms`) | **`131.9 ms`** (`129.1 ms`) | `26` / `2,386` / `2,338` |
| `selfhost` (`76.2k` LOC, PGO\*) | `131.3 ms` (`127.9 ms`) | `135.6 ms` (`132.1 ms`) | `26` / `2,386` / `2,323` |
| `squid-lang` (`148.2k` LOC, unprofiled) | `393.6 ms` (`387.2 ms`) | `402.0 ms` (`389.0 ms`) | `172` / `8,303` / `8,227` |
| `squid-lang` (`148.2k` LOC, PGO\*) | **`386.4 ms`** (`375.0 ms`) | **`381.0 ms`** (`374.0 ms`) | `172` / `8,303` / `8,227` |

### 3B. Cold One-Shot Emits (`--jobs 8`, 3 Alternating Rounds, 100% SHA-256 Bit-Exact)

| Workload | Unprofiled `v2026.5-2` | PGO\* `v2026.5-2` | Output size |
|---|---:|---:|---:|
| `selfhost` (`76.2k` LOC) Wasm64 `-O0` (`--wasm-max-pages 262144`) | **`0.560 s`** | **`0.537 s`** | `5.46 MB` |
| `selfhost` (`76.2k` LOC) Wasm64 `-O2` (`--wasm-max-pages 262144`) | **`0.643 s`** | **`0.604 s`** | `8.50 MB` |
| `selfhost` (`76.2k` LOC) C emit `-O0` | **`0.578 s`** | **`0.543 s`** | `32.50 MB` |
| `selfhost` (`76.2k` LOC) C emit `-O2` | **`0.650 s`** | **`0.622 s`** | `47.70 MB` |
| `squid-lang` (`148.2k` LOC) C emit `-O0` (`--header`) | **`2.560 s`** | **`2.467 s`** | `77.76 MB` |
| `squid-lang` (`148.2k` LOC) C emit `-O2` (`--header`) | **`2.361 s`** | **`2.258 s`** | `97.84 MB` |

### 3C. Large-Codebase Native Binary Builds (Zero-Clang `wtime-aot`, Split `clang-23` & Upstream Goose `v2026.5`, 3 Rounds)

- **Zero-Clang `wtime-aot` standalone static ELFs on `selfhost` (`76.2k` LOC, `--jobs 8`):**
  - `x64 -O0`: `0.560 s` Wasm64 + `0.338 s` `wtime-aot` = **`0.898 s`** end-to-end (`0.875 s` PGO\*, `11.83 MB` static ELF, verified `--version`).
  - `x64 -O2`: `0.643 s` Wasm64 + `0.513 s` `wtime-aot` = **`1.156 s`** end-to-end (`1.117 s` PGO\*, `17.30 MB` static ELF, verified `--version` and bit-exact `sorting.wasm` compilation — **`63.8×` faster** than upstream `v2026.5` native build).
  - `aarch64 -O0`: `0.560 s` Wasm64 + `0.301 s` `wtime-aot` = **`0.861 s`** end-to-end (`0.838 s` PGO\*, `11.87 MB` static ELF). *(Note: `aarch64 -O2` currently exceeds `wtime-aot`'s 16 MiB liveness cap on one heavily inlined `selfhost` function.)*
- **Downstream `clang-23` C builds (split `G_UNITS` vs monolithic single-TU & upstream Goose `v2026.5`):**

| Configuration | Compile wall | Link wall | Total wall | End-to-end (emit + cc) | CPU time | Notes |
|---|---:|---:|---:|---:|---:|---|
| `selfhost` (`76.2k` LOC) `-O0`, **8 split units** | `1.210 s` | `0.061 s` | **`1.271 s`** | **`1.849 s`** (`1.814 s*`) | `8.58 s` | **`5.0×`** faster Clang step than 1u monolithic (cached runtime `.o`) |
| `selfhost` (`76.2k` LOC) `-O0`, monolithic 1 unit | `6.325 s` | — | `6.325 s` | `6.903 s` (`6.868 s*`) | `6.07 s` | Single-TU compile + link baseline |
| `selfhost` (`76.2k` LOC) `-O2`, **8 split units** | `9.402 s` | `0.071 s` | **`9.473 s`** | **`10.123 s`** (`10.095 s*`) | `60.70 s` | **`7.3×`** faster e2e than upstream; verified bit-exact `selfhost` Wasm64 |
| `selfhost` (`76.2k` LOC) `-O2`, **Upstream `v2026.5` `build`** | `38.522 s` C emit | `~35.22 s` Clang | — | **`73.745 s`** | `71.08 s` | `4.63 MB` ELF (`25.95 MB` C, warm runtime); verified bit-exact `selfhost` Wasm64 |
| `squid-lang` (`148.2k` LOC) `-O0`, **16 split units** | `3.356 s` | — | **`3.356 s`** | — | `40.19 s` | `--header` C library units (`8u`: `3.759 s`) |
| `squid-lang` (`148.2k` LOC) `-O2`, **16 split units** | `14.203 s` | — | **`14.203 s`** | — | `155.51 s` | `--header` C library units (`8u`: `17.826 s`) |

### 3D. Paired Check Comparison vs Upstream Goose `v2026.5` (`os.wait4` CPU & Wall Time)

| Workload & compiler | Median wall | Median `wait4` CPU | Peak RSS | Single-core CPU speedup | Exit / notes |
|---|---:|---:|---:|---:|---|
| `selfhost` (`76.2k` LOC) — `goosew v2026.5-2` `--jobs 8` (unprof / PGO\*) | **`0.607 s`** / **`0.590 s`** | `0.944 s` / `0.920 s` | `381 MB` / `378 MB` | — | `rc=0` |
| `selfhost` (`76.2k` LOC) — `goosew v2026.5-2` `--jobs 1` (unprof) | `0.617 s` | **`0.606 s`** | **`267 MB`** | **`61.4×`** (`2.3×` less RAM) | `rc=0` |
| `selfhost` (`76.2k` LOC) — Upstream Goose `v2026.5` `check` | `38.414 s` | `37.231 s` | `609 MB` | `1.0×` | **`rc=0`** (full clean check!) |
| `squid-lang` (`148.2k` LOC) — `goosew v2026.5-2` `--jobs 8` (unprof / PGO\*) | **`2.565 s`** / **`2.443 s`** | `3.422 s` / `3.227 s` | `1,265 MB` / `1,271 MB` | — | `rc=0` |
| `squid-lang` (`148.2k` LOC) — `goosew v2026.5-2` `--jobs 1` (unprof) | `2.378 s` | **`2.342 s`** | **`949 MB`** | **`20.8×`** (`2.2×` less RAM) | `rc=0` |
| `squid-lang` (`148.2k` LOC) — Upstream Goose `v2026.5` `check` | `49.551 s` | `48.816 s` | `2,085 MB` | `1.0×` | `rc=1` (stops after lifetime check on `parse/symbols.goose:172` §9.2) |

Raw data: [`large_codebases.json`](large_codebases.json) · Script: [`measure_large_codebases.py`](measure_large_codebases.py) · Chart generator: [`plot.py`](plot.py)

## Reproduce

```sh
.venv/bin/python bench/results/2026-12-06/v2026.5-benchmarks/measure_dev_and_runtime.py < /dev/null
python3 bench/results/2026-12-06/v2026.5-benchmarks/measure_large_codebases.py < /dev/null
python3 bench/results/2026-12-06/v2026.5-benchmarks/plot.py < /dev/null
```
