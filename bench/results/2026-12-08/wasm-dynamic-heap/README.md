# Experimental Lifetime-Guided Dynamic Segregated Heap (`--wasm-dynamic-heap`, `2026-12-08`)

Paired A/B evaluation of an opt-in **Lifetime-Guided Dynamic Segregated Heap** (`--wasm-dynamic-heap`) versus the default equal fixed linear-memory partitions in `goosew --target wasm-direct`, measured on the **exact same compiler binary** (`build/dev/bin/goosew`) across Wasm32 and Wasm64.

With `--wasm-dynamic-heap` OFF (default), emitted `.wasm` output is **100% bit-for-bit identical (0-byte delta)** to `main`.

![Wasm32 linear memory grown: Fixed partitions vs --wasm-dynamic-heap](wasm_dynamic_heap_memory.svg)

![Runtime wall-time ratio: --wasm-dynamic-heap vs Fixed partitions](wasm_dynamic_heap_speed.svg)

## Architecture Summary

In upstream Goose, each growable array reserves its own virtual memory arena so pointers/slices (`T&`, `T[:]`) never invalidate on `push()`. WebAssembly linear memory has no `mmap`/`mprotect`, so `goosew`'s default direct backend divides linear memory into `N` equal fixed partitions — which wastes `(N - 1)/N` of memory when one array is large and `N - 1` arrays are tiny, and eagerly triggers `memory.grow` up to the partition's upper offset.

`--wasm-dynamic-heap` replaces fixed partitions with a **hybrid lifetime-guided design** inside a single standard Wasm linear memory (no extra host imports, no Wasm multi-memory required):

1. **Whole-program borrow-across-grow planner (`cg_plan_heap_owners`):** A conservative two-pass static analysis marks growable arrays (`T[>..]`, `T[<>..]` with fixed, owner-free, relative-free elements) as heap-eligible iff no element reference (`T&`) or slice (`T[:]`) derived from them can remain live across a reallocation of that owner. Arrays that may be borrowed across growth (or stored as struct fields, captured, or returned in multi-value tuples) stay **pinned** in fixed regions with stable addresses.
2. **Segregated power-of-2 heap + scoped LIFO reclamation:** Heap-placed owners keep the exact same 6-word control header (`word 2` tagged odd = heap, even = pinned footer pointer) and link onto an intrusive LIFO cleanup stack (`global 13`) unwound deterministically on block/loop/function exit (`$heap_unwind`), mirroring Goose's lexical ownership with zero GC.
3. **Zero-copy frontier extension & safe self-reference free:** Each allocated block carries a 2-word pre-base header `[cap_bytes, next_free]` so freeing never overwrites payload bytes (`xs.push(xs[0])` and `xs.append(xs)` remain 100% sound). When an array sits at the heap bump frontier (`global 12`), `$heap_grow` extends it in place without copying, and `$heap_free` rewinds the frontier directly.

## Pinned Environment, Sources & Tools

| Item | Identity |
|---|---|
| Host | `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (AMD Ryzen 7 7800X3D, 8C/16T) |
| **Compiler (`goosew`)** | `goose-to-wasm v2026.6-2 (Goose v2026.6)` (`build/dev/bin/goosew`, SHA-256 `bd2ff5bdcfeb7d37...`) |
| Git base / branch | `91310423b12d9f2a` (`exp/dynamic-memory`) |
| Rust Wasmtime host | `host/rust/target/release/goose-wasmtime` (SHA-256 `ba000d8c26570ab2...`) |
| JavaScript runtime | Node `v26.13.1` (`scripts/run_wasm.mjs`, V8 `--no-liftoff` / default SAB queue) |
| Schedule & load note | **ABBA counterbalanced interleaved A/B pairs** (1 warmup + 5 samples Wasm32, 1 + 3 Wasm64; workstation start `loadavg 8.25, 9.39, 10.02`); 100% byte-identical stdout / stage-2 `.wasm` verified on every pair |
| Raw data & scripts | [`results.json`](results.json) · [`measure.py`](measure.py) · [`plot.py`](plot.py) · [`workloads/`](workloads/) |

---

## 1. Capacity & Stability Matrix (Default `16 MiB` Wasm32, `-O2`)

| Frozen Workload | Fixed Partitions (Default) | `--wasm-dynamic-heap` | Takeaway |
|---|---|---|---|
| [`many_small_one_big.goose`](workloads/many_small_one_big.goose) (`60` tiny + `1 × 8 MiB`) | **TRAP** (`data region exhausted` at `270 KiB`/region, `61` regions, `16.00 MiB` grown) | **PASS** (`38.2 ms`, `0` pinned regions, **`8.56 MiB`** grown) | Eliminates equal-split starvation on imbalanced array sizes |
| [`sorting_750k.goose`](workloads/sorting_750k.goose) (`750k` `i32` merge + quicksort, `3 MiB`/array) | **TRAP** (`data region exhausted` at `2.79 MiB`/region, `5` regions) | **PASS** (`128.3 ms`, `0` pinned regions, **`12.56 MiB`** grown) | Real workload fits in default `16 MiB` without `--wasm-max-pages` or region profiles |
| [`loop_churn_80m.goose`](workloads/loop_churn_80m.goose) (`5,000 × 16 KiB` = `80 MiB` cumulative) | PASS (`40.8 ms`, `1` region, `16.00 MiB` grown) | **PASS** (**`36.7 ms`**, `0` pinned regions, **`1.00 MiB`** grown) | Scoped LIFO cleanup reclaims every iteration with zero leak and `16×` less linear memory |
| [`interleaved_4x2m.goose`](workloads/interleaved_4x2m.goose) (`4 × 2 MiB` lockstep in `16 MiB`) | **PASS** (`10.7 ms`, `4` regions, `16.00 MiB` grown) | **TRAP** (`data region exhausted` at `14.56 MiB`, `0` pinned regions) | **Key trade-off:** non-coalescing power-of-2 free lists leave ~`8 MiB` of smaller old blocks alongside `8 MiB` live |
| [`interleaved_4x2m.goose`](workloads/interleaved_4x2m.goose) (reference at `32 MiB` max) | PASS (`10.9 ms`, `4` regions, `32.00 MiB` grown, `29.5 MiB` RSS) | PASS (`14.0 ms`, `0` pinned regions, **`16.56 MiB`** grown, `30.8 MiB` RSS) | At `32 MiB`, dynamic still uses `1.93×` less linear memory, at `+29%` push-copy wall time |

---

## 2. Paired A/B Benchmarks (Memory Footprint, RSS, Speed, Size, Compile Time)

Every row below ran the exact same `build/dev/bin/goosew` binary in ABBA interleaved order and verified **100% output byte-identity** (stdout for Wasm32 workloads; emitted `.wasm` bytes for Wasm64 `selfhost`).

### Linear Memory, Pinned Regions, Peak Host RSS & Binary Size

| Workload | Pinned Regions (`Fix → Dyn`) | Linear `memory.size` (`Fix → Dyn`) | Peak Host RSS (`Fix → Dyn`, Wasmtime) | `.wasm` Size (`Fix → Dyn`) | Compile Time (`Fix → Dyn`) |
|---|---:|---:|---:|---:|---:|
| `examples/life.goose` (`-O2`) | `5 → 0` | `16.00 → 1.00 MiB` (**`16.0×` smaller**) | `21.2 → 20.6 MiB` | `25,625 → 27,354 B` (`+6.7%`) | `7.16 → 7.62 ms` |
| `examples/sorting.goose` (`-O2`) | `9 → 1` | `12.81 → 1.00 MiB` (**`12.8×` smaller**) | `27.9 → 28.5 MiB` | `74,178 → 77,292 B` (`+4.2%`) | `16.78 → 15.66 ms` |
| `mandelbrot_tiles.goose` (`-O2`, 4t) | `1 → 0` | `16.00 → 1.00 MiB` (**`16.0×` smaller**/worker) | `27.1 → 20.6 MiB` (**`-6.5 MiB`**) | `4,748 → 5,584 B` (`+17.6%`) | `4.22 → 3.55 ms` |
| `queue_pipeline.goose` (`-O2`, 4t) | `3 → 3` (hybrid) | `16.00 → 8.31 MiB` (**`1.92×` smaller**) | `40.9 → 25.6 MiB` (**`-15.3 MiB`**) | `8,962 → 11,965 B` (`+33.5%`) | `3.38 → 3.45 ms` |
| `loop_churn_80m.goose` (`-O2`) | `1 → 0` | `16.00 → 1.00 MiB` (**`16.0×` smaller**) | `20.6 → 20.6 MiB` | `13,576 → 14,324 B` (`+5.5%`) | `4.30 → 4.17 ms` |
| `push_growth_micro.goose` (`-O2`) | `5 → 0` | `16.00 → 8.56 MiB` (**`1.87×` smaller**) | `23.1 → 22.3 MiB` | `15,725 → 16,797 B` (`+6.8%`) | `4.49 → 4.98 ms` |
| `selfhost` W64 `4 GiB` → `squares.goose` (`-O0`) | `949 → 763` (`-186`) | `3,044 → 2,965 MiB` (`+8.8%` cap/region) | `670.8 → 750.0 MiB` (`+11.8%`) | `7,690,069 → 8,371,519 B` (`+8.9%`) | `701.3 → 737.6 ms` |
| `selfhost` W64 `64 GiB` → `selfhost` (`-O0`) | `949 → 763` (`-186`) | `49.60 → 47.65 GiB` (`+8.9%` cap/region) | `1,039.5 → 1,084.4 MiB` (`+4.3%`) | `7,690,069 → 8,371,519 B` (`+8.9%`) | `715.5 → 667.3 ms` |

### Runtime Wall Time (ABBA Counterbalanced Medians & Paired Ratios)

| Workload & Engine | Fixed Median (Min) | Dynamic Median (Min) | Median Ratio | Paired Median Ratio |
|---|---:|---:|---:|---:|
| `examples/life` (Wasmtime) | `21.09 ms` (`17.54`) | **`20.63 ms`** (`17.23`) | `0.978×` (`-2.2%`) | `0.880×` |
| `examples/life` (Node `--no-liftoff`) | `59.61 ms` (`56.26`) | `62.28 ms` (`61.33`) | `1.045×` (`+4.5%`) | `1.068×` |
| `examples/sorting` (Wasmtime) | `75.40 ms` (`67.64`) | **`72.70 ms`** (`61.91`) | `0.964×` (`-3.6%`) | `0.983×` |
| `examples/sorting` (Node `--no-liftoff`) | `111.77 ms` (`104.30`) | `115.16 ms` (`111.51`) | `1.030×` (`+3.0%`) | `1.043×` |
| `mandelbrot_tiles` 1t (Wasmtime) | `732.74 ms` (`718.87`) | **`725.84 ms`** (`714.96`) | `0.991×` (`-0.9%`) | `0.995×` |
| `mandelbrot_tiles` 4t (Wasmtime) | `201.26 ms` (`195.14`) | `202.43 ms` (`195.35`) | `1.006×` (`+0.6%`) | `1.006×` |
| `mandelbrot_tiles` 4t (Node `--no-liftoff`) | `282.75 ms` (`275.48`) | **`282.20 ms`** (`274.26`) | `0.998×` (`-0.2%`) | `0.998×` |
| `queue_pipeline` 4t (Wasmtime) | `21.68 ms` (`19.91`) | **`21.63 ms`** (`20.74`) | `0.998×` (`-0.2%`) | `1.015×` |
| `queue_pipeline` 4t (Node SAB) | `88.11 ms` (`84.75`) | **`87.18 ms`** (`84.62`) | `0.989×` (`-1.1%`) | `0.993×` |
| `loop_churn_80m` (Wasmtime) | `38.26 ms` (`36.27`) | **`35.95 ms`** (`35.05`) | **`0.940×`** (`-6.0%`) | `0.940×` |
| `loop_churn_80m` (Node `--no-liftoff`) | `72.14 ms` (`70.62`) | **`71.23 ms`** (`70.11`) | `0.987×` (`-1.3%`) | `0.987×` |
| `push_growth_micro` (Wasmtime) | `18.35 ms` (`16.36`) | **`17.94 ms`** (`17.45`) | `0.978×` (`-2.2%`) | `1.047×` |
| `push_growth_micro` (Node `--no-liftoff`) | `60.79 ms` (`58.34`) | `68.93 ms` (`64.25`) | `1.134×` (`+13.4%`) | `1.101×` |
| `selfhost` W64 `4 GiB` → `squares` (Wasmtime) | **`969.70 ms`** (`924.02`) | `1,073.53 ms` (`1,057.18`) | `1.107×` (`+10.7%`) | `1.144×` |
| `selfhost` W64 `64 GiB` → `selfhost` (Wasmtime) | `13.06 s` (`12.94 s`) | **`12.17 s`** (`12.01 s`) | **`0.932×`** (`-6.8%`) | **`0.920×`** |

---

## 3. Correctness Verification

- **Wasm32 conformance (`--wasm-dynamic-heap`, `-O0` & `-O2`):** `4,777 / 4,779` passed, **`0` unexpected failures** (`tests/conformance/known-gaps.json`: `2` known open gaps).
- **Wasm64 conformance (`--wasm-dynamic-heap --wasm-memory64`, `-O0` & `-O2`):** `4,773 / 4,779` passed, **`0` unexpected failures** (`tests/conformance/known-gaps-memory64.json`: `6` known open gaps).
- **Stage-2 Wasm64 self-compilation:** `selfhost/main.goose` compiled with `--wasm-dynamic-heap --wasm-memory64` compiles itself to a **7,690,069-byte `.wasm` binary that is 100% byte-identical** to the fixed-partition Wasm64 compiler.
- **Dedicated unit suite (`tests/test_wasm_dynamic_heap.py`):** 9 tests covering capacity beyond fixed-partition limits, 12–16× linear memory reduction, pinned safety for borrows across `push()`, self-push/self-append (`xs.push(xs[0])`, `xs.append(xs)`), 80 MiB loop-scope reclamation with zero leak, `.clear()`/`.pop()`/`.resize()`/named returns, host `goose.reserve` (`os.read_file`), multi-instance threaded workers, and `--cache-dir` key isolation.
- **Flag-off zero-overhead check:** `squares`, `life`, `sorting`, `mandelbrot_tiles`, and `queue_pipeline` are **0-byte delta bit-identical** to `main`.

---

## 4. Honest Verdict & Next Steps

### Where `--wasm-dynamic-heap` clearly helps
- **Massive linear-memory reduction (`12.8× – 16.0×`)** on typical Wasm32 applications and multithreaded worker pools (`life`, `sorting`, `mandelbrot_tiles`, `loop_churn_80m`), plus **real physical RAM savings (`-6.5 MiB` on `mandelbrot_tiles`, `-15.3 MiB` / `-37.5%` on 4-thread `queue_pipeline`)** where fixed partitions touch pages across multiple workers.
- **Dramatically better capacity stability on imbalanced array workloads** (`many_small_one_big`, `sorting_750k`) that trap under equal fixed partitions unless the user manually raises `--wasm-max-pages` or trains a `--wasm-region-profile`.
- **Runtime speed parity or modest wins on Wasmtime** (`0.93× – 1.01×`, including **`-6.0%`** on `loop_churn_80m` and **`-6.8%`** on full Wasm64 `selfhost` self-compilation thanks to denser memory locality and `-186` fewer scattered pinned regions, plus `+8.9%` more headroom per remaining pinned region).

### Current prototype limitations (why it stays opt-in for now)
1. **Non-coalescing power-of-2 free lists:** Lockstep interleaved growth of multiple large arrays (`interleaved_4x2m` in `16 MiB`) suffers up to `2×` fragmentation overhead compared to contiguous fixed partitions. Adding adjacent boundary-tag or buddy coalescing in `$heap_free` would close this gap.
2. **Struct-embedded growable fields stay pinned:** In `selfhost/main.goose`, `763 / 949` regions remain pinned because growable arrays live inside `&ref`-passed structs (`Program`, `CgModule`, `CgFunc`). Field-level borrow-across-grow analysis would move most of those onto the dynamic heap too.
3. **Code size & cold-JIT overhead:** Hybrid modules pay `+4%` to `+9%` `.wasm` size (`+33.5%` on tiny `9 KiB` modules from the 4 fixed-size heap helpers) and `+10.7%` cold-JIT latency on short Wasm64 compiler invocations (`selfhost -> squares`) because each reserve checks the runtime heap/pinned tag bit. Specializing monomorphic reserve sites when a header's placement is statically known would remove both the size overhead and branch cost.
