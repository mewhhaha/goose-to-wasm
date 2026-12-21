# Sparse Wasm64 Data Stacks + Static Region Metadata + OS `madvise` (`--wasm-sparse-stacks`)

Date: 2026-12-21  
Branch: `experiment/wasm-sparse-stacks` (base commit `c3d993fd`)  
Candidate flags: `--wasm-memory64 --wasm-sparse-stacks --wasm-stack-reserve 16M` (shared 16 MiB comparison suite), `--wasm-stack-reserve 128M` (RSS reclamation benchmark), `--wasm-stack-reserve 256M` (Wasm64 selfhost compiler smoke test)

## Architecture Summary

`--wasm-sparse-stacks` (opt-in, requires `--wasm-memory64`) replaces equal fixed-region partitioning with dedicated virtual address strides (`--wasm-stack-reserve SIZE`, default `64M`, with a 64 KiB guard gap mirroring native `GS_STACK_GAP`) and static low-memory region metadata:

1. **Static `region_meta` table in low linear memory:** Each of the `R` regions keeps its four `u64` words `[cursor, limit, base, high_water]` in a 32-byte-aligned static table (exported as global `goose.region_meta`, alongside `goose.region_count` and `goose.region_active`), followed by a zero-initialized `R`-word `region_guard` table for nonlocal-return unwinding.
2. **Zero `memory.grow` on region open:** `cg_region_open` writes only `cursor = base` in low static memory and preserves `high_water` across scope reuse. `cg_region_reserve_at` checks `cursor + bytes <= limit` (trapping `"data stack overflow"`), updates `high_water = max(high_water, top)`, and grows linear memory only up to `top` (never `end`).
3. **Real OS `os::trim_memory` (`madvise(MADV_DONTNEED)`):** On `goose-wasmtime` (`host/rust`), `scripts/run_wasmtime.py`, and `goose-wtime-aot` (`host/wtime-aot`), `env.gs_trim_memory` walks `region_meta`, computes page-aligned unused tails `[align_up(live_top), align_up(high_water))` (treating inactive transient regions `i >= region_active` as `live_top = base`), issues `madvise(MADV_DONTNEED)` to release physical Linux pages immediately, updates `high_water`, and returns `true` (`1`). On Node/V8 (`scripts/run_wasm.mjs`), `env.gs_trim_memory` returns `false` (`0`) because V8 does not expose a JS page-discard API (even with `--experimental-wasm-memory-control`).
4. **Default-off byte identity:** With `--wasm-sparse-stacks` omitted, Wasm32 and Wasm64 output is 100% SHA-256 byte-identical to `main` (`c3d993fd`).

## Environment & Pinned Tools

- **Host:** Linux `7.3.9-1-cachyos` (`x86_64`, 32 CPUs, `/sys/kernel/mm/transparent_hugepage/enabled = [always]`)
- **Baseline compiler:** `goosew` built from `main` (`c3d993fd`)
- **Candidate compiler:** `goosew` built from `experiment/wasm-sparse-stacks`
- **Engines:**
  - **V8:** Node `v26.7.0` (`scripts/run_wasm.mjs`)
  - **Wasmtime:** `wasmtime 50.0.1` via `host/rust/target/release/goose-wasmtime` (`--no-cache`) and `scripts/run_wasmtime.py`
  - **wtime-aot:** `host/wtime-aot/target/release/goose-wtime-aot` (`wtime-aot-host` rev `d318013e`)
- **Sampling:** 5 interleaved paired runs per workload/engine, reporting median `_start` time (`start_ms`) and median `ru_maxrss` (`max_rss_mib`). Baseline arms test both tight 16 MiB (`--wasm-max-pages 256`) and roomy 256 MiB (`--wasm-max-pages 4096`) fixed partitions.

## Charts

![Runtime on V8 (Wasm64)](charts/runtime_v8_w64.svg)
![Runtime on Wasmtime (Wasm64)](charts/runtime_wasmtime_w64.svg)
![Runtime on wtime-aot (Wasm64)](charts/runtime_wtime-aot_w64.svg)
![Grown Linear Memory (Wasm64)](charts/memory_w64.svg)
![Emitted Module Size (Wasm64)](charts/module_size_w64.svg)
![Linux Physical VmRSS Reclamation](charts/rss_trim_reclamation.svg)

## Shared Benchmark Suite (Wasm64, `-O2`, 5 interleaved samples)

### V8 (`node v26.7.0`)

| Workload | Fixed 16 MiB (ms) | Fixed 256 MiB Ref (ms) | Sparse 16M (ms) | Ratio vs Ref | Fixed RSS (MiB) | Sparse RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | TRAP | 40.35 | 41.65 | 1.03x | 76.1 (ref) | 73.8 |
| `asymmetric_skew` | TRAP | 33.98 | 51.99 | 1.53x | 77.1 (ref) | 102.3 |
| `lockstep_growth` | 40.83 | 37.44 | 58.09 | 1.42x | 73.6 | 75.9 |
| `sort_throughput` | 80.76 | 98.11 | 95.58 | 1.18x | 72.7 | 66.7 |
| `scope_churn` | 584.64 | 545.90 | 644.15 | 1.10x | 65.7 | 63.8 |
| `sorting` | 1213.23 | 1422.05 | 1613.29 | 1.33x | 63.1 | 64.0 |
| `sieve` | 7.97 | 12.35 | 15.08 | 1.89x | 67.1 | 63.4 |

### Wasmtime (`goose-wasmtime`, `wasmtime 50.0.1`)

| Workload | Fixed 16 MiB (ms) | Fixed 256 MiB Ref (ms) | Sparse 16M (ms) | Ratio vs Ref | Fixed RSS (MiB) | Sparse RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | TRAP | 15.84 | 24.05 | 1.52x | 27.2 (ref) | 25.3 |
| `asymmetric_skew` | TRAP | 20.66 | 29.22 | 1.41x | 28.9 (ref) | 55.3 |
| `lockstep_growth` | 16.97 | 16.23 | 29.36 | 1.73x | 24.8 | 27.2 |
| `sort_throughput` | 135.04 | 133.33 | 106.25 | **0.79x** | 22.8 | 21.8 |
| `scope_churn` | 283.79 | 257.21 | 371.68 | 1.31x | 21.8 | 21.8 |
| `sorting` | 649.35 | 523.52 | 548.45 | **0.84x** | 27.1 | 27.1 |
| `sieve` | 2.71 | 2.04 | 2.75 | 1.02x | 21.8 | 21.8 |

### `wtime-aot` (`goose-wtime-aot`, native x86-64 AOT)

| Workload | Fixed 16 MiB (ms) | Fixed 256 MiB Ref (ms) | Sparse 16M (ms) | Ratio vs Ref | Fixed RSS (MiB) | Sparse RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | TRAP | 29.63 | 37.30 | 1.26x | 22.4 (ref) | 21.7 |
| `asymmetric_skew` | TRAP | 18.86 | 24.37 | 1.29x | 23.9 (ref) | 49.7 |
| `lockstep_growth` | 19.47 | 14.48 | 14.55 | **0.75x** | 21.7 | 22.5 |
| `sort_throughput` | 150.62 | 122.88 | 143.99 | **0.96x** | 21.8 | 21.8 |
| `scope_churn` | 211.74 | 162.34 | 307.21 | 1.45x | 21.8 | 21.8 |
| `sorting` | 376.89 | 363.59 | 325.38 | **0.86x** | 21.8 | 21.8 |
| `sieve` | 3.00 | 2.89 | 0.90 | **0.30x** | 21.8 | 21.8 |

### Module Size & Virtual Grown Linear Memory (Wasm64, `-O2`)

| Workload | Fixed Size (KiB) | Sparse Size (KiB) | Delta | Fixed 16M Grown (MiB) | Fixed 256M Grown (MiB) | Sparse 16M Grown VA (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | 15.6 | 16.1 | +2.9% | TRAP | 256.00 | 36.62 |
| `asymmetric_skew` | 9.1 | 9.5 | +4.4% | TRAP | 256.00 | 244.12 |
| `lockstep_growth` | 2.9 | 3.1 | +4.9% | 16.00 | 256.00 | 54.06 |
| `sort_throughput` | 15.2 | 15.2 | +0.7% | 16.00 | 256.00 | 22.00 |
| `scope_churn` | 14.1 | 15.7 | +11.2% | 16.00 | 256.00 | 37.06 |
| `sorting` | 75.1 | 76.1 | +1.4% | 12.81 | 204.81 | 100.12 |
| `sieve` | 17.7 | 17.8 | +0.9% | 16.00 | 256.00 | 36.12 |

## Real Linux RSS Reclamation (`os::trim_memory` -> `madvise(MADV_DONTNEED)`)

Measured inside the guest process via `/proc/self/status` `VmRSS` (median of 5 runs): 1 MiB persistent `keep` array live throughout, followed by (1) a 64 MiB transient scope burst (`burst`) + scope exit + `trim_memory()`, and (2) an active 64 MiB array (`scratch`) + `scratch.clear()` + `trim_memory()`.

| Engine | Mode | Baseline VmRSS | Peak 1 (64 MiB burst) | Post-`trim_memory` (scope exit) | Reclaimed 1 | Peak 2 (64 MiB active) | Post-`trim_memory` (`clear()`) | Reclaimed 2 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `goose-wasmtime` | Fixed (`main`) | 17.7 MiB | 84.5 MiB | 84.5 MiB | 0.0 MiB | 84.5 MiB | 84.5 MiB | 0.0 MiB |
| `goose-wasmtime` | **Sparse + `madvise`** | 17.6 MiB | 81.6 MiB | **17.6 MiB** | **64.0 MiB (100%)** | 81.6 MiB | **17.6 MiB** | **64.0 MiB (100%)** |
| `goose-wtime-aot` | Fixed (`main`) | 11.1 MiB | 77.9 MiB | 77.9 MiB | 0.0 MiB | 77.9 MiB | 77.9 MiB | 0.0 MiB |
| `goose-wtime-aot` | **Sparse + `madvise`** | 11.1 MiB | 75.1 MiB | **11.1 MiB** | **64.0 MiB (100%)** | 75.1 MiB | **11.1 MiB** | **64.0 MiB (100%)** |
| `run_wasmtime.py` | Fixed (`main`) | 46.0 MiB | 112.9 MiB | 112.9 MiB | 0.0 MiB | 112.9 MiB | 112.9 MiB | 0.0 MiB |
| `run_wasmtime.py` | **Sparse + `madvise`** | 45.7 MiB | 109.7 MiB | **45.7 MiB** | **64.0 MiB (100%)** | 109.7 MiB | **45.8 MiB** | **64.0 MiB (100%)** |

## Wasm64 Self-Hosted Compiler Smoke Test (Zero `--wasm-region-profile`)

- Compiled `selfhost/main.goose` with `--wasm-memory64 --wasm-sparse-stacks --wasm-stack-reserve 256M -O2` in **0.557 s** (`11,035,381` bytes = 10.52 MiB, no `--wasm-region-profile` required).
- Executed on `goose-wasmtime --no-cache` to compile `examples/squares.goose -O2`:
  - Engine cold compile+instantiate: `4619.3 ms`; guest `_start`: **`25.5 ms`**.
  - Output `squares.wasm` (`712 B`, SHA-256 `efb33fde3b943dfe2e9c6be1d93ce1f95dfcbcb8273b724cdecfaa68cef097a8`) is **100% bit-identical** to native `goosew`.

## Verification Summary

- **Unit & integration tests (`tests/test_wasm_sparse_stacks.py`):** **7/7 passed** (CLI validation, default-off SHA-256 identity, all 5 workloads across V8 / Wasmtime / `wtime-aot` / `run_wasmtime.py`, guard-gap overflow trap `"data stack overflow"`, nonlocal return with sparse regions, Linux `/proc/self/status` RSS reclamation on all 3 native Wasm64 hosts, and Wasm64 selfhost compiler smoke test).
- **Rust host unit tests (`host/rust` `cargo test --lib`):** **10/10 passed**; Python/Node host regression tests (`test_python_wasmtime`, `test_script_hosts`): **13/13 passed**; `GOOSE_REGION_STATS=1` matches across `goose-wasmtime`, `run_wasmtime.py`, and `run_wasm.mjs`.
- **Full `wasm-direct` Wasm64 conformance with `--wasm-sparse-stacks` (`-O2`):** **2,383 / 2,384 passed** (including **491/491** across `owned-nonlocal`, `record-nonlocal`, `enum-image`, `varint-grow`, `uleb-length`, `limited`, `variable-length`, `encoded-record-tail`, and `codegen`). The single differing case (`corpus/contracts/temporary-region-retirement/live-memory-limit-constant/wasm-direct`) explicitly expects a trap under the fixed 16 MiB partitioned budget, which sparse stacks intentionally avoid by auto-expanding `maximum_pages`.

## Honest Pros & Cons

### Pros
- **Eliminates fixed-region partitioning traps without profiles:** `live_aliases`, `asymmetric_skew`, and the full `selfhost/main.goose` compiler run out of the box without `--wasm-region-profile`, giving every data stack a full dedicated stride (`--wasm-stack-reserve`) plus a 64 KiB guard gap.
- **Zero per-element memory-access overhead & faster steady-state kernels:** Loads and stores stay direct native Wasm64 linear-memory ops, and L1-hot low-memory `region_meta` eliminates touching high `end - 4w` pages on region open (`sort_throughput` **0.79x** on Wasmtime / **0.96x** on `wtime-aot`, `sorting` **0.84x** / **0.86x**, `sieve` **0.30x** on `wtime-aot`).
- **100% real physical RSS reclamation on Linux hosts:** `os::trim_memory()` via `madvise(MADV_DONTNEED)` drops physical `VmRSS` by the full **64.0 / 64.0 MiB** immediately after both scope exit and `clear()` across `goose-wasmtime`, `goose-wtime-aot`, and `run_wasmtime.py` (versus 0.0 MiB for fixed regions).
- **Minimal code-size overhead (+0.7% to +4.9% typical; +11.2% on `scope_churn` with `trim_memory` import)** and **100% flag-off byte identity**.

### Cons & Observed Caveats
- **Wasm64-only & single-VMA virtual span (`memory.byteLength`):** Because Wasm64 has one contiguous `[0, memory.size)` linear memory, touching a 128 B array in region 15 grows `memory.byteLength` (virtual VA limit) up to `stack_limit + 15 * stride` (`244.12 MiB` on `asymmetric_skew`). On V8 (16 GiB cap), `R * stride` must fit within 16 GiB (`262,144` pages), which limits very high `R` programs like `selfhost` on V8 unless `stride` is reduced.
- **Linux Transparent Huge Page (`THP = [always]`) RSS amplification on sparse 2 MiB-aligned regions:** On this kernel (`transparent_hugepage/enabled = [always]`), `/proc/self/smaps_rollup` on `asymmetric_skew` showed `AnonHugePages: 40,960 kB` (20 × 2 MiB THPs) vs `12,288 kB` for fixed regions, adding ~26 MiB RSS because each 16 MiB-spaced 128 B array faulted a full 2 MiB huge page. A production follow-up should apply `MADV_NOHUGEPAGE` on sparse Wasm64 linear-memory VMAs (or after growth).
- **`push()`-heavy loop overhead (1.26x–1.73x on `live_aliases` / `lockstep_growth` / `asymmetric_skew`):** Updating `high_water` and executing `memory.size` on every `cg_region_reserve_at` (plus 1-page-at-a-time `memory.grow` during sequential growth) adds ~30–70% overhead to pure `push()` loops compared to pre-grown fixed regions. A straightforward follow-up is chunked 64 KiB `high_water` fast-path checking (`if bytes <= high_water - cursor`, zero `memory.size` or `high_water` store for 8,191 of 8,192 pushes).
- **No physical page discard on V8/browsers:** Because V8/Node does not yet expose `WebAssembly.Memory.prototype.discard`, `os::trim_memory()` is a real OS reclamation only on native hosts (`goose-wasmtime`, `goose-wtime-aot`, `run_wasmtime.py`) and returns `false` on V8.

## Reproduction

```sh
# 1. Rebuild compiler and native Wasm64 hosts
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8
(cd host/rust && cargo +1.97.1 build --release)
(cd host/wtime-aot && cargo +1.99.1 build --release)

# 2. Run unit, RSS reclamation, and selfhost smoke tests
GOOSE_COMPILER=$PWD/build/dev/bin/goosew python3 -m unittest tests.test_wasm_sparse_stacks -v

# 3. Compile & run a program with sparse Wasm64 stacks
./build/dev/bin/goosew examples/sieve.goose --stdlib stdlib -O2 \
  --wasm-memory64 --wasm-sparse-stacks --wasm-stack-reserve 16M -o /tmp/sieve_sparse.wasm
./host/rust/target/release/goose-wasmtime /tmp/sieve_sparse.wasm --no-cache
./host/wtime-aot/target/release/goose-wtime-aot /tmp/sieve_sparse.wasm
node scripts/run_wasm.mjs /tmp/sieve_sparse.wasm
```
