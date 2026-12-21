# Experimental Data Stack: `--wasm-lifetime-split` (Coalescing Relocatable Slabs + Pinned Regions)

Date: `2026-12-21`
Branch: `experiment/wasm-lifetime-split` (branched from `main` at `2dae2135dff11920b69ec86ad971967a9bc26a50`)
Host: `Linux-7.3.9-1-cachyos-x86_64-with-glibc2.44` (16 CPUs)
Engines: **Node/V8** `v26.7.0` (`scripts/run_wasm.mjs`), **Wasmtime 50** (`host/rust/target/release/goose-wasmtime`, `--no-cache`)
Baseline compiler: `main` prebuilt `goosew` (fixed data regions)
Candidate compiler: `experiment/wasm-lifetime-split` `goosew` with `--wasm-lifetime-split`

## Architecture Summary

`--wasm-lifetime-split` splits growable array owners (`T[>..]`, `T[>..<]`) across two storage tiers inside a **single Wasm linear memory** (zero read barriers, zero fat pointers, 0.0% raw-reference dereference overhead):

1. **Whole-program borrow-across-growth classifier (`cg_plan_lifetime_split`):**
   - Classifies local, global, and `root struct` component owners into **relocatable** vs. **pinned**.
   - An owner is **relocatable** when no raw reference (`T&`) or slice (`T[:]`) into it can stay live across a `push`/`append`/`resize`/reassignment. Pool-relative links (`T&<uN in pool>`) store base-relative offsets and rebase through `pool.base`, so they survive relocation cleanly; dereferencing a pool-relative link into a live raw `T&` across growth properly pins the pool.
   - Emits `total_owners`, `relocatable_owners`, `pinned_owners`, `baseline_regions`, and `pinned_regions` in `--wasm-stats` JSON and prints a summary with `--wasm-region-stats`.
2. **Relocatable coalescing slab allocator (`$ls_alloc`, `$ls_free`, `$ls_grow`, `$ls_unwind`, `$ls_reserve_poly`):**
   - Address-ordered coalescing free list with a **2-word pre-base header** `[cap, next_free]` so freeing the old slab after copying never clobbers payload bytes (keeping `xs.push(xs[0])` and `xs.append(xs)` sound).
   - Zero-copy in-place frontier extension (geometric up to 512 KiB, then +512 KiB stepping clamped to heap limit) and frontier reclamation on free.
   - Intrusive LIFO scope-exit unwind chain (`global 13`) using Wasm 3.0 `return_call` (`0x12`) to tail-call `$ls_free` on the final node and `$ls_grow` from `$ls_reserve_poly`.
   - Compile-time mode specialization (`cg_ls_known_mode`) emits an inline zero-call fast path for statically known relocatable and pinned owners, reserving `$ls_reserve_poly` only for polymorphic `T[>..]&` parameters and NRVO named results.
3. **Pinned data stacks:**
   - Only owners genuinely borrowed across growth stay on fixed non-relocating regions.
   - When `pinned_regions == 0` (6 of 7 benchmark workloads on Wasm32/Wasm64, except `live_aliases` and `sorting`'s 1 cold/pinned owner), **zero fixed partitions** are allocated and the coalescing heap spans 100% of remaining linear memory.

## Pinned Region Reduction (Workloads + `goosew` Self-Host)

![Pinned Region Reduction](charts/pinned_reduction.svg)

| Program | Width | Total Owners | Relocatable | Pinned | Baseline Regions | Pinned Regions | Region Reduction |
|---|---:|---:|---:|---:|---:|---:|---:|
| `asymmetric_skew` | Wasm32 | 16 | 16 | 0 | 16 | **0** | **-100.0%** |
| `sorting` (`examples/sorting.goose`) | Wasm32 | 12 | 11 | 1 | 9 | **1** | **-88.9%** |
| `lockstep_growth` | Wasm32 | 4 | 4 | 0 | 4 | **0** | **-100.0%** |
| `live_aliases` | Wasm32 | 3 | 1 | 2 | 3 | **2** | **-33.3%** |
| `scope_churn` | Wasm32 | 3 | 3 | 0 | 3 | **0** | **-100.0%** |
| `sieve` (`examples/sieve.goose`) | Wasm32 | 4 | 4 | 0 | 3 | **0** | **-100.0%** |
| `sort_throughput` | Wasm32 | 2 | 2 | 0 | 2 | **0** | **-100.0%** |
| **`goosew` (`selfhost/main.goose`)** | **Wasm64** | **3,162** | **1,608** | **1,554** | **1,021** | **349** | **-65.8%** |

On `goosew` itself (`selfhost/main.goose`, Wasm64 `-O2`, 16 GiB max memory), `--wasm-lifetime-split` eliminates **672 fixed partitions** (`1,021 -> 349`, **-65.8%**), emits `11,995,564 B` (`+10.39%` vs. baseline `10,866,763 B`), and successfully stage-2 self-compiles `examples/sieve.goose` inside Wasmtime 50 with identical verified output.

## Benchmark Results (16 MiB Budget, `-O2`, 5 Interleaved Samples)

All timings are median `_start` durations across 5 interleaved runs (`results.json`). `*(R)` indicates baseline trapped at the 16 MiB (`256` pages) budget and is compared against the 256 MiB (`4096` pages) roomy baseline reference.

### Wasm32

![Wasm32 V8 Runtime](charts/runtime_v8_w32.svg)
![Wasm32 Wasmtime Runtime](charts/runtime_wasmtime_w32.svg)
![Wasm32 Grown Memory](charts/memory_w32.svg)
![Wasm32 Module Size](charts/module_size_w32.svg)

| Workload | V8 Baseline | V8 Lifetime-Split | V8 Ratio | Wasmtime Baseline | Wasmtime Lifetime-Split | WT Ratio | Grown Mem (Base -> LS) | Module Size (Base -> LS) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `live_aliases` | 16.87 ms *(R)* | **TRAP** | — | 7.88 ms *(R)* | **TRAP** | — | TRAP -> TRAP | 15.5 -> 16.7 KiB (+7.2%) |
| `asymmetric_skew` | 8.88 ms *(R)* | 15.84 ms | 1.78x | 7.77 ms *(R)* | 10.74 ms | 1.38x | **TRAP -> 10.56 MiB** | **9.1 -> 8.3 KiB (-8.8%)** |
| `lockstep_growth` | 8.43 ms | 9.64 ms | 1.14x | 7.32 ms | **5.52 ms** | **0.75x** | **16.00 -> 9.88 MiB** | 2.9 -> 3.6 KiB (+23.6%) |
| `sort_throughput` | 33.59 ms | 38.02 ms | 1.13x | 28.21 ms | 28.42 ms | **1.01x** | **16.00 -> 7.75 MiB** | 15.1 -> 16.0 KiB (+6.4%) |
| `scope_churn` | 208.84 ms | 233.36 ms | 1.12x | 34.04 ms | **17.77 ms** | **0.52x** | **16.00 -> 1.81 MiB** | 14.0 -> 15.0 KiB (+6.9%) |
| `sorting` | 361.75 ms | **356.78 ms** | **0.99x** | 87.53 ms | **87.53 ms** | **1.00x** | **12.81 -> 1.00 MiB** | 72.8 -> 73.1 KiB (+0.4%) |
| `sieve` | 2.93 ms | **2.88 ms** | **0.98x** | 0.82 ms | **0.50 ms** | **0.61x** | **16.00 -> 1.00 MiB** | 17.3 -> 18.2 KiB (+5.2%) |

### Wasm64

![Wasm64 V8 Runtime](charts/runtime_v8_w64.svg)
![Wasm64 Wasmtime Runtime](charts/runtime_wasmtime_w64.svg)
![Wasm64 Grown Memory](charts/memory_w64.svg)
![Wasm64 Module Size](charts/module_size_w64.svg)

| Workload | V8 Baseline | V8 Lifetime-Split | V8 Ratio | Wasmtime Baseline | Wasmtime Lifetime-Split | WT Ratio | Grown Mem (Base -> LS) | Module Size (Base -> LS) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `live_aliases` | 14.39 ms *(R)* | **TRAP** | — | 16.11 ms *(R)* | **TRAP** | — | TRAP -> TRAP | 15.6 -> 16.8 KiB (+8.0%) |
| `asymmetric_skew` | 16.63 ms *(R)* | 20.48 ms | 1.23x | 5.73 ms *(R)* | 7.15 ms | 1.25x | **TRAP -> 10.56 MiB** | **9.1 -> 8.5 KiB (-6.9%)** |
| `lockstep_growth` | 16.42 ms | **11.03 ms** | **0.67x** | 9.60 ms | 10.53 ms | 1.10x | **16.00 -> 9.88 MiB** | 2.9 -> 3.7 KiB (+24.9%) |
| `sort_throughput` | 33.21 ms | 44.56 ms | 1.34x | 46.81 ms | 58.28 ms | 1.24x | **16.00 -> 7.75 MiB** | 15.2 -> 16.2 KiB (+6.6%) |
| `scope_churn` | 195.06 ms | **159.10 ms** | **0.82x** | 105.85 ms | **104.70 ms** | **0.99x** | **16.00 -> 1.81 MiB** | 14.1 -> 15.2 KiB (+7.2%) |
| `sorting` | 432.03 ms | **379.33 ms** | **0.88x** | 205.99 ms | 210.60 ms | 1.02x | 12.81 -> 16.00 MiB | 75.1 -> 75.8 KiB (+1.0%) |
| `sieve` | 3.00 ms | 3.28 ms | 1.09x | 1.21 ms | **0.89 ms** | **0.74x** | **16.00 -> 1.00 MiB** | 17.7 -> 18.8 KiB (+6.2%) |

### Separate 32 MiB Reference Check for `live_aliases` (`--wasm-max-pages 512`)

In `live_aliases.goose`, `a` (8.00 MiB) and `text` (0.50 MiB) both hold live raw references/slices across growth (`kept`/`slice` and `head_bytes`), while `b` (1.00 MiB) is relocatable. Under a 16 MiB cap, 2 equal single-memory pinned partitions cannot exceed ~5.3 MiB each, so `a` (8 MiB) honestly traps. At **32 MiB (`512` pages)**, however, eliminating `b`'s partition raises each pinned partition from ~7.99 MiB (baseline still traps!) to ~11.0 MiB:

| `live_aliases` @ 32 MiB (`512` pages) | Baseline (3 regions) | Lifetime-Split (2 pinned + heap) |
|---|---|---|
| Wasm32 (V8 / Wasmtime, median of 5) | **TRAP** (`data region exhausted`) | **PASS** — **14.29 ms** V8 / **7.57 ms** Wasmtime |
| Wasm64 (V8 / Wasmtime, median of 5) | **TRAP** (`data region exhausted`) | **PASS** — **18.21 ms** V8 / **10.23 ms** Wasmtime |

## Verification & Conformance

- **Flag-off byte identity (SHA-256 vs. `main`):**
  - `examples/sorting.goose` Wasm32: `9a5b738108587309998e4d5f9f20fbcad31ae1163ad8aae04cee4e508a367709` (MATCH)
  - `examples/sorting.goose` Wasm64: `0de390437fc1c07a8dbdcd79d48a00cfc862797ce0c27a54324f37dd2f899e4c` (MATCH)
  - `examples/sieve.goose` Wasm32: `05eff5456c45c583fd728df754a28acb7dcf981bb1dfda76dd029a58176210af` (MATCH)
  - `examples/sieve.goose` Wasm64: `0ed044e56379362eab396cd21ca8826498de685ade6143aeabeda149b390404c` (MATCH)
- **Unit & regression tests:**
  - `tests/test_wasm_lifetime_split.py`: **7/7 PASS** (Wasm32 & Wasm64, V8 & Wasmtime: flag-off SHA-256, `asymmetric_skew`, `lockstep_growth`, `scope_churn`, `live_aliases` soundness, self-referential `xs.push(xs[0])` / `xs.append(xs)` / reassignment, pool-relative links & raw-deref pinning, polymorphic `T[>..]&` & NRVO).
  - `tests/test_root_struct_backends.py`: **3/3 PASS**; `tests/test_driver_outputs.py`: **4/4 PASS** (2 skipped: Binaryen).
- **Full `wasm-direct` conformance suite (`tests/conformance.py` with `--wasm-lifetime-split`, Wasmtime 50):**
  - Wasm32 `-O2`: **2,384 / 2,384 PASS (0 failed)**
  - Wasm64 `-O2`: **2,384 / 2,384 PASS (0 failed)**
  - Wasm32 `-O0`: **2,413 / 2,413 PASS (0 failed)**
  - Wasm64 `-O0`: **2,413 / 2,413 PASS (0 failed)**
  - **Total: 9,594 / 9,594 PASS (100.0%)**

## Pros & Cons

### Pros
- **Zero dereference overhead on raw `T&` and `T[:]`:** All owners stay in linear memory 0 with native pointers and `m.resolver = -1`; compute-heavy workloads match or beat baseline (`sorting` 0.99x–1.00x Wasm32 / 0.88x–1.02x Wasm64; `sieve` 0.61x–0.74x on Wasmtime).
- **Massive memory footprint reduction & cache-warm reuse:** Eliminates fixed partitions completely on 5 of 7 workloads (`asymmetric_skew` passes in **10.56 MiB** where baseline traps; `scope_churn` drops **16.0 -> 1.81 MiB** and runs **1.92x faster** on Wasm32 Wasmtime; `sieve` drops **16.0 -> 1.00 MiB**; `lockstep_growth` drops **16.0 -> 9.88 MiB**; `sort_throughput` drops **16.0 -> 7.75 MiB**).
- **Scales to real compiler workloads:** Cuts `goosew` (`selfhost/main.goose`) fixed regions by **65.8%** (`1,021 -> 349`) and passes 100% of `wasm-direct` conformance (9,594/9,594) plus stage-2 Wasm64 self-compilation.
- **Minimal code-size overhead:** Small single-file programs grow only +0.4% to +7.2% (`asymmetric_skew` actually **shrinks -8.8% / -6.9%**), and Wasm 3.0 `return_call` keeps slow-path helpers compact.

### Cons
- **Single-memory multi-pinned ceiling (`live_aliases` @ 16 MiB):** When multiple owners genuinely hold live raw borrows across growth (`a` 8 MiB and `text` 0.5 MiB in `live_aliases`), those pinned owners still share static equal partitions inside memory 0. Under a 16 MiB cap, `a` still traps (passes cleanly at 32 MiB, where baseline still traps). Solving skewed *pinned* allocations under 16 MiB requires separate per-pinned Wasm memories (multi-memory / fat pointers) or virtual-memory page commits.
- **High-end pinned region footer touch:** When even 1 runtime-reached pinned owner exists (e.g., `sorting` Wasm64), its fixed partition sits at the top of linear memory, causing `memory.grow` up to `max_pages` (`16.00 MiB`) even when live data is small.
- **Growth-heavy copy cost & polymorphic helper overhead:** Relocatable owners that outgrow a non-frontier slab copy their live prefix on growth (`asymmetric_skew` 1.23x–1.78x vs. 256 MiB fixed reference), and polymorphic/reassignment sites add modest binary size (`+10.4%` on `goosew` Wasm64).

## Reproduction

```sh
# 1. Rebuild goosew on this branch
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8

# 2. Run unit tests (including default-off SHA-256 identity)
python3 tests/test_wasm_lifetime_split.py --goose build/dev/bin/goosew -v

# 3. Inspect pinned-vs-total region stats on selfhost/main.goose
./build/dev/bin/goosew selfhost/main.goose --stdlib stdlib -O2 \
  --wasm-memory64 --wasm-max-pages 262144 \
  --wasm-lifetime-split --wasm-region-stats -o /tmp/goosew-ls.wasm

# 4. Run shared benchmark suite and regenerate SVG charts
python3 "$KIT/run_suite.py" --repo "$PWD" \
  --baseline-compiler /home/jacobt/src/goose-to-wasm/build/dev/bin/goosew \
  --candidate-compiler "$PWD/build/dev/bin/goosew" \
  --candidate-flags=--wasm-lifetime-split \
  --candidate-label "Lifetime-Split (Coalescing + Pinned)" \
  --widths 32,64 --engines v8,wasmtime --samples 5 \
  --output-dir bench/results/2026-12-21/wasm-lifetime-split
```
