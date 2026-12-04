# `goosew v2026.5-2` vs Upstream Goose `v2026.5` Benchmarks (`2026-12-04`)

Pinned head-to-head comparison of **`goose-to-wasm v2026.5-2`** against the official upstream **`goose v2026.5`** Linux x64 release (`runtime e5a0f153665a`) across everyday dev builds, production runtime kernels, and large real-world Goose codebases (**`selfhost/`** `76.1k` LOC and **`squid-lang`** `146.7k–148.2k` LOC).

## Pinned Environment, Sources & Tools

| Item | Identity |
|---|---|
| Host | `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (AMD Ryzen 7 7800X3D, 8C/16T) |
| Upstream C++ Goose | Official `v2026.5` Linux x64 release (`goose v2026.5 (runtime e5a0f153665a)`, verified against release `SHA256SUMS`, binary SHA-256 `5b70aa8b6304ce4625af89f3038a5b1e85007dd284de13238ae2bae6d1d48b59`, `GOOSE_CC=clang`, pre-warmed `GOOSE_HOME` runtime object before timing) |
| `goosew v2026.5-2` (unprofiled) | Single-TU `clang -std=gnu11 -O2` from Snapshot 87 fixed-point `bootstrap/seed.c.gz`, SHA-256 `bdbec82735fa2f71304ddb88317f1683fab93834f19ea759141926e91d4e97dc` |
| `goosew v2026.5-2` (PGO\*) | Verified Snapshot 87 Clang-23 PGO release binary, SHA-256 `403c39e6a275aba2f3e3752df81bbd56a50e550fda3d880f21670a997ae2c4b9` (labeled `*`) |
| C compiler & Wasm engines | `clang version 23.1.5`, `wasmtime 50.0.1` (Python `.cwasm`), `wtime-aot` (`../wtime` rev `2f9257c4097a`, SHA-256 `ed673fc07174bb52…`) |
| Large codebases | `selfhost/main.goose` (`76,068` LOC) and frozen read-only `../squid-lang` archive at `85cd9607addddad37e6ca4f86b1c8141aa6167d9` (`148,188` LOC); cold `goosew` and split `clang-23` reference series from same-day [`../goosew-compile-speed/`](../goosew-compile-speed/README.md), [`../clang-compile-speed/`](../clang-compile-speed/README.md), and [`../../../../selfhost/results/2026-12-04/snapshot-87/`](../../../../selfhost/results/2026-12-04/snapshot-87/README.md) (`squid-lang` `9fe2ce135ffd`, `146.7k` LOC) |
| Host load transparency | Suite 1–2 (`dev_and_runtime.json`, CPU 7): `loadavg 14.87 → 9.88` (5 alternating rounds). Suite 3A–3B (`watch_and_upstream.json`): `loadavg 22.57 → 32.85` due to concurrent host background builds; Suite 3B records kernel `os.wait4` CPU time (`user + sys`) alongside wall time so single-core comparisons remain unaffected by host preemption. |

---

## Suite 1 — Everyday Dev Loop (`8` Examples at `-O2`, CPU 7, 5 Alternating Rounds)

![18.5× faster builds on eight Goose examples](readme_overview.svg)

![Everyday dev loop: goosew v2026.5-2 Direct Wasm vs upstream Goose v2026.5](everyday_dev_loop.svg)

Median `-O2` build time across the 8 examples: **`6.05 ms`** (`goosew v2026.5-2` Direct Wasm, unprofiled; **`6.04 ms`** PGO\*) vs **`111.9 ms`** (upstream `goose v2026.5 build --cc clang -O2` with pre-warmed runtime cache) — **`18.5×` faster**. Every unprofiled and PGO `.wasm` output was verified byte-identical, and all 8 upstream executables matched `examples/expected/*.out` byte-for-byte.

| Program | `goosew` `--check` | Upstream `v2026.5` `check` | `goosew` Wasm `-O2` | `goosew` PGO\* Wasm `-O2` | `goosew` + `wtime-aot x64` | Upstream `v2026.5` `build -O2` | Direct Wasm Speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| `squares` | `3.34 ms` | `3.29 ms` | **`3.25 ms`** | `3.25 ms` | `7.06 ms` | `70.7 ms` | **21.8×** |
| `sieve` | `5.02 ms` | `12.24 ms` | **`6.69 ms`** | `6.33 ms` | `14.73 ms` | `113.6 ms` | **17.0×** |
| `sudoku` | `5.42 ms` | `11.15 ms` | **`6.65 ms`** | `6.07 ms` | `12.82 ms` | `106.0 ms` | **15.9×** |
| `vm` | `5.37 ms` | `10.22 ms` | **`5.88 ms`** | `6.70 ms` | `17.53 ms` | `110.3 ms` | **18.7×** |
| `life` | `4.85 ms` | `12.83 ms` | **`5.48 ms`** | `5.54 ms` | `17.35 ms` | `126.1 ms` | **23.0×** |
| `tour` | `4.98 ms` | `4.06 ms` | **`5.32 ms`** | `5.33 ms` | `18.24 ms` | `101.6 ms` | **19.1×** |
| `maze` | `6.06 ms` | `13.28 ms` | **`6.21 ms`** | `6.01 ms` | `18.24 ms` | `136.9 ms` | **22.0×** |
| `sorting` | `12.89 ms` | `34.42 ms` | **`14.04 ms`** | `14.00 ms` | `41.20 ms` | `252.4 ms` | **18.0×** |

Raw data: [`dev_and_runtime.json`](dev_and_runtime.json) · Script: [`measure_dev_and_runtime.py`](measure_dev_and_runtime.py)

---

## Suite 2 — Production Runtime Speed (`6` Kernels at `-O2`, CPU 7, 5 Alternating Rounds)

![Compiled program runtime at -O2: goosew v2026.5-2 vs upstream Goose v2026.5](runtime_speed.svg)

All native binaries compiled with `clang 23.1.5 -O2` (single-TU `goosew --target c -O2` matching `goosew --target c -O2 --run`, and upstream `goose v2026.5` `build --cc clang -O2` / `--standalone`). Every engine verified 100% bit-exact (`examples/expected/*.out` and strict IEEE-754 Mandelbrot checksum `1038538536`).

| Benchmark | Upstream `v2026.5` Native `-O2` | `goosew v2026.5-2` Native `-O2` | `goosew` `wtime-aot x64` (zero-Clang) | `goosew` Wasmtime (`.cwasm`)\* |
|---|---:|---:|---:|---:|
| `sorting` | `57.79 ms` | `53.78 ms` | **`41.73 ms`** | `64.84 ms` |
| `life` | **`2.73 ms`** | `4.88 ms` | `4.31 ms` | `15.99 ms` |
| `sudoku` | **`5.81 ms`** | `6.80 ms` | `8.93 ms` | `7.86 ms` |
| `sieve` | `2.00 ms` | `1.94 ms` | **`1.61 ms`** | **`1.48 ms`** |
| `maze` | `1.69 ms` | `1.86 ms` | **`1.59 ms`** | **`1.40 ms`** |
| `mandelbrot` (`2048×2048`, kernel clock) | `2.618 s` | `2.607 s` | **`2.402 s`** | **`2.062 s`** |

*\*Wasmtime `.cwasm` runs in-process; the other three columns measure whole-process ELF wall time (except `mandelbrot`, which reports its in-program monotonic kernel clock across all four engines).*

---

## Suite 3 — Large Codebases: `selfhost` (`76.1k` LOC) & `squid-lang` (`146.7k–148.2k` LOC)

![Large real-world Goose codebases: selfhost and squid-lang](large_codebases.svg)

### 3A. Resident `--watch` Incremental Rebuilds (`-O0`, `--jobs 8`, Direct Wasm64, 5 Rounds, 100% Bit-Exact)

Every round edits a real source file (`selfhost/driver.goose` or `squid-lang/compiler-goose/src/compile.goose`) and verifies round-0 output SHA-256 against a cold one-shot compile (`life_cache_hit: true` on all edits; measured under concurrent host `loadavg 22.6–32.9`).

| Project & binary | Scalar edit median (min) | Structural edit median (min) | Reused modules / typed / Wasm bodies |
|---|---:|---:|---:|
| `selfhost` (`76.1k` LOC, unprofiled) | `318.7 ms` (`242.9 ms`) | `312.6 ms` (`291.7 ms`) | `26` / `2,385` / `2,385` |
| `selfhost` (`76.1k` LOC, PGO\*) | **`191.8 ms`** (`150.8 ms`) | **`201.4 ms`** (`171.6 ms`) | `26` / `2,385` / `2,385` |
| `squid-lang` (`148.2k` LOC, unprofiled) | `596.4 ms` (`460.6 ms`) | **`512.8 ms`** (`494.5 ms`) | `172` / `8,303` / `8,227` |
| `squid-lang` (`148.2k` LOC, PGO\*) | `617.7 ms` (`445.7 ms`) | `602.0 ms` (`469.1 ms`) | `172` / `8,303` / `8,227` |

### 3B. Paired Check Comparison vs Upstream Goose `v2026.5` (`os.wait4` CPU & Wall Time)

| Workload & compiler | Median wall | Median `wait4` CPU | Peak RSS | Single-core CPU speedup | Exit / notes |
|---|---:|---:|---:|---:|---|
| `selfhost` (`76.1k` LOC) — `goosew v2026.5-2` `--jobs 8` (unprof / PGO\*) | **`0.639 s`** / **`0.577 s`** | `0.961 s` / `0.855 s` | `417 MB` / `413 MB` | — | `rc=0` |
| `selfhost` (`76.1k` LOC) — `goosew v2026.5-2` `--jobs 1` (unprof) | `0.647 s` | **`0.628 s`** | **`302 MB`** | **`25.0×`** (`2.8×` less RAM) | `rc=0` |
| `selfhost` (`76.1k` LOC) — Upstream Goose `v2026.5` `check` | `17.347 s` | `15.712 s` | `849 MB` | `1.0×` | `rc=1` (stops after lifetime check on 2 `selfhost`-internal diagnostics: `gp_parse_spmd_dispatch` & `life_alias`) |
| `squid-lang` (`148.2k` LOC) — `goosew v2026.5-2` `--jobs 8` (unprof / PGO\*) | `3.647 s` / `4.206 s` | `4.002 s` / `3.660 s` | `1,353 MB` / `1,360 MB` | — | `rc=0` (heavy load `23–33`; quiet cold C emit is `2.77 s` / `2.05 s*`) |
| `squid-lang` (`148.2k` LOC) — `goosew v2026.5-2` `--jobs 1` (unprof) | `3.242 s` | **`3.049 s`** | **`992 MB`** | **`24.6×`** (`2.0×` less RAM) | `rc=0` |
| `squid-lang` (`148.2k` LOC) — Upstream Goose `v2026.5` `check` | `104.073 s` | `74.885 s` | `1,953 MB` | `1.0×` | `rc=1` (stops after lifetime check on `parse/symbols.goose:172` §9.2) |

Raw data: [`watch_and_upstream.json`](watch_and_upstream.json) · Script: [`measure_watch_and_upstream.py`](measure_watch_and_upstream.py) · Chart generator: [`plot.py`](plot.py)

## Reproduce

```sh
.venv/bin/python bench/results/2026-12-04/v2026.5-benchmarks/measure_dev_and_runtime.py
python3 bench/results/2026-12-04/v2026.5-benchmarks/measure_watch_and_upstream.py
python3 bench/results/2026-12-04/v2026.5-benchmarks/plot.py
```
