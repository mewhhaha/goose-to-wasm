# Compiler-Native Wasm 3.0 Pooled Multi-Memory Data Stacks (`--wasm-multi-memory`)

**Date:** 2026-12-21  
**Branch:** `experiment/wasm-multi-memory-pool` (base `main` at `2dae2135dff11920b69ec86ad971967a9bc26a50`)  
**Scope:** PR 3 of 4 experimental Goose data-stack architectures — compiler-native Wasm 3.0 multi-memory bank pool (`--wasm-multi-memory`, `--wasm-multi-memory-count N`) plus opt-in Wasm Phase 3 1-byte custom page sizes (`--wasm-custom-page-sizes`) directly inside `selfhost/` (no post-link rewriter), **Hardened (Round 2)** for tight-loop parity on Cranelift/V8 and pool-overflow resilience on 82k-LOC `goosew` self-hosting.

---

## Architecture Summary (Hardened Round 2)

1. **`1 + K` Wasm memories (`K = min(R, --wasm-multi-memory-count)`, default cap `96`):**
   - `memory 0` (standard 64 KiB pages): static data, activation frames, array control headers, unified `R`-slot metadata & bank-tag tables, runtime free-bank stack, overflow spillover slot stack (when `R > K`), and a static 16 KiB (4 KiB for tiny budgets) host I/O staging buffer.
   - `memory 1..K`: independent data-stack banks starting at **0 initial pages** (0 bytes) and growing on demand independently. Default cap `96` stays strictly under Wasmtime 50's 100-memory module limit while V8 users can raise `--wasm-multi-memory-count` up to `4096`.
   - Global 12 (`$mm_grown_bytes`, `i64`) enforces the combined `--wasm-max-pages * 65536` byte budget across all `1 + K` memories.
   - Exported `goose.grown_bytes() -> i64` returns the exact sum of grown bytes across `memory 0..K`.
2. **Tagged virtual addresses & zero-dispatch `memory 0` / SIMD fast paths:**
   - `va >= 0` (sign bit 0): direct `memory 0` access — activation frames, frame locals (`f.frame + off`), control headers (`wc_load`/`wc_store`), compiler metadata, and SROA spills bypass bank dispatch completely; fixed-size SIMD 128-bit vector copy/clear executes directly on `memory 0` when `(dst | src) >= 0`.
   - `va < 0` (sign bit 1): virtual bank address `(1 << SIGN_BIT) | (bank << SHIFT) | off`.
     - **Wasm64:** `SHIFT = 32` (up to 4 GiB per bank, or `SHIFT = 48` if `--wasm-max-pages > 65535`).
     - **Wasm32:** dynamic `SHIFT = 31 - ceil(log2(K + 1))` (e.g., 64 MiB/bank for `K = 16`, 16 MiB/bank for `K = 96`).
3. **Round 2 Cranelift & V8 Tight-Loop Hardening:**
   - **Pass-2 exact-`K` specialization:** For modules with `K <= 16` (`-O2`, `<= 512` functions), `generate_wasm` re-emits with the exact bank count `K` and shift/mask constants known at body-emission time.
   - **Inline small-`K` loop dispatch:** Because Wasmtime 50 defaults to `Inlining::No`, loops (`loop_depth > 0`) emit balanced flat `if/else` dispatch directly at call sites for `K <= 4` (and inline `memory 0` + `bank 1` fast paths for `5 <= K <= 16`) with zero function calls.
   - **Loop bank specialization (`cg_loop` & `cg_for`):** Compact scalar-indexing loops (`K <= 16`, `-O2`) decode the hottest hoisted slice/array's bank (`0..K`) and bank-local offset **once before the loop**, dispatch via `br_table` over `0..K`, and emit direct single-instruction `*.load mem=b` / `*.store mem=b` inside the loop body (eliminating all per-element dispatch in `insertion_sort`, `merge_sort`, `bsearch`, and `for x in xs`).
   - **Split hot/cold dispatch helpers:** Out-of-line `MM_LD_*` / `MM_ST_*` helpers use flat `if/else` for `K <= 4` and check `memory 0` + banks `1..4` inline before tail-calling (`return_call`) cold `br_table` helpers for banks `5..K`.
   - **Bulk `memory.fill` in `resize` & fast same-bank `memory.copy`:** Growable array `resize` uses `MM_FILL` (`memory.fill $b`) instead of scalar store loops, cutting `scope_churn` by >100×.
4. **Pool-Overflow Resilience & Lazy Empty-Array Open (`R > K`):**
   - When static region bound `R > K_cap` (such as 82k-LOC `selfhost/main.goose` with `R = 1021` under default `K = 96` or V8 `K = 256`), banks `1..K-1` serve as dedicated zero-copy banks and **bank `K` acts as a shared overflow spillover arena** partitioned into reusable stride-aligned slots.
   - Empty `A_GROW` / `A_GROWSHRINK` owners open lazily (`MM_OPEN_LAZY` pointing at a zero-byte sentinel in `memory 0`) without consuming a bank until their first non-zero reservation (`MM_GROW_FOR`) or assignment (`MM_ENSURE_BOUND`). On `selfhost/main.goose`, this keeps 265 empty globals and ~500 empty transients out of the pool so the 95 hottest active regions (including 61 MiB `nodes` and 39 MiB `tokens`) get dedicated banks `1..95` while the remaining 196 smaller non-zero regions spill cleanly into bank `96`.
5. **Phase 3 `--wasm-custom-page-sizes` (`(pagesize 1)` on Wasmtime 50):**
   - Emits Phase 3 custom-page-size memory limits (`0x09` for Wasm32, `0x0d` for Wasm64, `log2 = 0` → 1-byte pages) for data-stack banks `1..K` while keeping `memory 0` at 64 KiB pages.
   - Growth policy uses 64-byte geometric doubling up to 64 KiB before switching to 64 KiB increments, clamped to the shared budget.

---

## Pinned Test & Benchmark Environment

- **Host:** Linux x86_64 (16 CPUs)
- **Baseline compiler:** `main` @ `2dae2135` (`clean-base-bin/bin/goosew`)
- **Candidate compiler:** `build/dev/bin/goosew` (`experiment/wasm-multi-memory-pool`, Round 2 hardened)
- **Engines:**
  - **V8:** `14.6.202.34-node.28` via Node `v26.7.0` (`scripts/run_wasm.mjs`)
  - **Wasmtime:** `50.0.1` via `host/rust/target/release/goose-wasmtime --no-cache` (default Cranelift speed with `Inlining::No`; `wasm_multi_memory = true`, `wasm_custom_page_sizes = true`) and Python `wasmtime==50.0.1` (`scripts/run_wasmtime.py`) for exact `goose.grown_bytes()` queries
- **Settings:** `-O2`, tight budget `--wasm-max-pages 256` (16 MiB cap; roomy baseline reference `--wasm-max-pages 4096` = 256 MiB when baseline traps at 16 MiB), 5 interleaved samples per workload/engine/width; median `_start` time reported.

### Verification Summary

- **Default flag-off SHA-256 byte-identity:** **8 / 8 exact matches** across `examples/sorting.goose` & `examples/sieve.goose`, `-O0` & `-O2`, Wasm32 & Wasm64.
- **Unit suite (`tests/test_wasm_multi_memory.py`):** **12 / 12 passed** across V8 and Wasmtime 50, Wasm32 and Wasm64 (covering `live_aliases`, `asymmetric_skew`, `lockstep_growth`, `scope_churn`, cross-bank copy, 30-scope bank reuse, pool-overflow spillover resilience at `K=2` & `K=4` under 64 KiB and `(pagesize 1)`, small-`K` inline & loop bank specialization at `-O0` & `-O2`, cross-bank budget enforcement, virtual-slice host I/O + `abort`, CLI validation, and Phase 3 `(pagesize 1)` memory reduction).
- **Full `wasm-direct` conformance suite (`tests/conformance.py`, Wasmtime 50, `-O0` = 2,413 rows & `-O2` = 2,384 rows; 4,797 rows total per width):**
  - `--wasm-multi-memory --wasm-custom-page-sizes` (`(pagesize 1)`):
    - **Wasm32:** `-O0` **2,413 / 2,413 (100.0%)**, `-O2` **2,384 / 2,384 (100.0%)** — **4,797 / 4,797 (100.0%, 0 failures)**!
    - **Wasm64:** `-O0` **2,413 / 2,413 (100.0%)**, `-O2` **2,384 / 2,384 (100.0%)** — **4,797 / 4,797 (100.0%, 0 failures)**!
  - `--wasm-multi-memory` (standard 64 KiB pages):
    - **Wasm32:** `-O0` **2,401 / 2,413 (99.5%)**, `-O2` **2,372 / 2,384 (99.5%)** — **4,773 / 4,797 (99.5%)**. All 12 failures per level are `maximum_pages = 2` (128 KiB) temporary-region-retirement fixtures where `memory 0` (64 KiB) + 2 simultaneous 64 KiB banks (128 KiB) physically require 192 KiB > 128 KiB.
    - **Wasm64:** `-O0` **2,401 / 2,413 (99.5%)**, `-O2` **2,372 / 2,384 (99.5%)** — **4,773 / 4,797 (99.5%)**.
  - **Overflow spillover stress (`--wasm-multi-memory --wasm-multi-memory-count 4 --wasm-custom-page-sizes`, `-O2`):** **2,384 / 2,384 (100.0%)** on both Wasm32 and Wasm64!

---

## Round 1 vs Hardened Round 2 Delta

Round 2 eliminates the Cranelift uninlined-helper cliff (`Inlining::No`) and scalar `resize` loop while keeping identical 44%–92% memory reductions and zero traps under 16 MiB:

| Workload | W32 Wasmtime R1 → R2 | W64 Wasmtime R1 → R2 | W32 V8 R1 → R2 | W64 V8 R1 → R2 |
| --- | ---: | ---: | ---: | ---: |
| `sorting` | **6.53× → 1.00×** (627.0 → 118.7 ms, **5.3× faster**) | **5.77× → 1.19×** (715.6 → 152.0 ms, **4.7× faster**) | **2.45× → 1.05×** (951.5 → 436.8 ms, **2.2× faster**) | **2.87× → 0.93×** (1031.1 → 452.0 ms, **2.3× faster**) |
| `sort_throughput` | **3.08× → 1.25×** (115.2 → 39.7 ms, **2.9× faster**) | **2.46× → 1.26×** (110.2 → 58.0 ms, **1.9× faster**) | **1.92× → 1.31×** (90.9 → 51.5 ms, **1.8× faster**) | **1.86× → 1.34×** (87.0 → 65.3 ms, **1.3× faster**) |
| `scope_churn` | **3.72× → 0.03×** (147.1 → 1.3 ms, **113× faster**) | **1.40× → 0.01×** (156.0 → 1.3 ms, **120× faster**) | **1.41× → 0.01×** (269.9 → 1.7 ms, **159× faster**) | **1.50× → 0.01×** (286.6 → 1.9 ms, **151× faster**) |
| `sieve` | **2.80× → 0.91×** (1.9 → 0.6 ms) | **1.53× → 1.03×** (1.7 → 1.2 ms) | **1.65× → 0.44×** (5.0 → 1.7 ms) | **1.93× → 0.66×** (5.2 → 2.0 ms) |
| `lockstep_growth` | **1.57× → 1.30×** (13.5 → 7.3 ms) | **1.69× → 1.28×** (15.4 → 11.8 ms) | **1.79× → 1.41×** (25.0 → 19.0 ms) | **1.78× → 1.23×** (29.0 → 21.4 ms) |
| `asymmetric_skew` | **2.38× → 1.51×** (11.6 → 10.4 ms) | **1.92× → 1.33×** (16.7 → 17.0 ms) | **1.61× → 1.33×** (20.3 → 19.1 ms) | **0.99× → 0.68×** (16.5 → 27.1 ms vs 39.6 ms base) |
| `live_aliases` | **1.62× → 1.45×** (9.6 → 14.6 ms vs 10.1 ms base) | **1.43× → 1.50×** (15.5 → 33.1 ms vs 22.1 ms base) | **1.50× → 1.30×** (26.5 → 24.3 ms) | **0.90× → 1.30×** (19.0 → 26.9 ms) |

![Round 1 vs Hardened Round 2 Delta](charts/hardening_delta.svg)

---

## Tier-2 Self-Hosting Evaluation (`selfhost/main.goose`, 82k LOC, Zero Region Profile)

Compiled `selfhost/main.goose` (`-O2 --wasm-memory64 --wasm-max-pages 262144` = 16 GiB cap, **no `--wasm-region-profile`**) and executed two real compiler workloads:
1. `compile_squares`: compile `examples/squares.goose -O2` and verify **SHA-256 bit-exact match** (`efb33fde...cef097a8`) against native `goosew`.
2. `check_selfhost`: full frontend + lifetime `--check` of the entire 82k-LOC `selfhost/main.goose`.

- **Runtime active-bank profile (`selfhost/main.goose`):** static `R = 1,021` regions (`266` global + `755` transient); during `compile_squares`, `126` regions are non-zero (`0.27 MiB` total, max `32 KiB`); during `check_selfhost`, `291` regions are non-zero (`1/266` global + `290/755` transient, `211.91 MiB` total; top two are `#274` = `61.08 MiB` and `#273` = `39.38 MiB`). Under default `K = 96`, lazy open + spillover bank `96` places the 95 hottest regions on dedicated banks `1..95` and spills the 196 smaller active regions seamlessly into bank `96`. (Fixed-region baseline traps on `check_selfhost` under 16 GiB with `data region exhausted`.)

| Configuration | `.wasm` Size | Engine | `compile_squares` (SHA-256) | `check_selfhost` (82k LOC) | Peak RSS (sq / check) |
| --- | ---: | --- | ---: | ---: | ---: |
| `--wasm-multi-memory` (default `K=96`, 64 KiB) | 9.29 MiB | **V8** | **PASS (exact)** · 95.7 ms | **PASS** · 2,743.4 ms | 140.3 / 430.5 MiB |
| `--wasm-multi-memory` (default `K=96`, 64 KiB) | 9.29 MiB | **Wasmtime 50** | **PASS (exact)** · 1.4 ms | **PASS** · 2,342.0 ms | 619.5 / 829.4 MiB |
| `--wasm-multi-memory --wasm-custom-page-sizes` (`K=96`, 1 B) | 9.29 MiB | **Wasmtime 50** | **PASS (exact)** · 1.5 ms | **PASS** · 2,385.2 ms | 655.6 / 833.9 MiB |
| `--wasm-multi-memory --wasm-multi-memory-count 256` (64 KiB) | 9.32 MiB | **V8** | **PASS (exact)** · 95.7 ms | **PASS** · 2,784.6 ms | 146.6 / 392.3 MiB |

Full structured measurements are recorded in [`selfhost_eval.json`](selfhost_eval.json).

---

## Benchmark Results: Fixed Regions vs Wasm 3.0 Multi-Memory Pool (Hardened, 64 KiB Pages)

`*` denotes baseline fixed regions trapped under the 16 MiB budget; baseline time is from the 256 MiB roomy reference run.

### Wasm32 (`-O2`, 16 MiB cap)

| Workload | Size Base / Cand | Grown Mem Base / Cand | V8 Base / Cand (Ratio) | Wasmtime Base / Cand (Ratio) |
| --- | ---: | ---: | ---: | ---: |
| `live_aliases` | 15.5 / 18.9 KiB | **TRAP** / **10.69 MiB** | 18.7* / 24.3 ms (1.30×) | 10.1* / 14.6 ms (1.45×) |
| `asymmetric_skew` | 9.1 / 11.5 KiB | **TRAP** / **11.94 MiB** | 14.3* / 19.1 ms (1.33×) | 6.9* / 10.4 ms (1.51×) |
| `lockstep_growth` | 2.9 / 5.9 KiB | 16.00 / **9.00 MiB** (-44%) | 13.5 / 19.0 ms (1.41×) | 5.6 / 7.3 ms (1.30×) |
| `sort_throughput` | 15.1 / 19.4 KiB | 16.00 / **4.88 MiB** (-70%) | 39.4 / 51.5 ms (1.31×) | 31.8 / 39.7 ms (1.25×) |
| `scope_churn` | 14.0 / 16.7 KiB | 16.00 / **2.25 MiB** (-86%) | 211.1 / **1.7 ms (0.01×)** | 42.8 / **1.3 ms (0.03×)** |
| `sorting` | 72.8 / 98.1 KiB | 12.81 / **1.50 MiB** (-88%) | 417.9 / 436.8 ms (1.05×) | 118.8 / **118.7 ms (1.00×)** |
| `sieve` | 17.3 / 20.1 KiB | 16.00 / **1.25 MiB** (-92%) | 3.9 / **1.7 ms (0.44×)** | 0.7 / **0.6 ms (0.91×)** |

![Wasm32 V8 Runtime](charts/runtime_v8_w32.svg)
![Wasm32 Wasmtime Runtime](charts/runtime_wasmtime_w32.svg)
![Wasm32 Grown Linear Memory](charts/memory_w32.svg)
![Wasm32 Module Size](charts/module_size_w32.svg)

### Wasm64 (`--wasm-memory64 -O2`, 16 MiB cap)

| Workload | Size Base / Cand | Grown Mem Base / Cand | V8 Base / Cand (Ratio) | Wasmtime Base / Cand (Ratio) |
| --- | ---: | ---: | ---: | ---: |
| `live_aliases` | 15.6 / 19.3 KiB | **TRAP** / **10.69 MiB** | 20.8* / 26.9 ms (1.30×) | 22.1* / 33.1 ms (1.50×) |
| `asymmetric_skew` | 9.1 / 12.1 KiB | **TRAP** / **11.94 MiB** | 39.6* / **27.1 ms (0.68×)** | 12.8* / 17.0 ms (1.33×) |
| `lockstep_growth` | 2.9 / 6.4 KiB | 16.00 / **9.00 MiB** (-44%) | 17.4 / 21.4 ms (1.23×) | 9.2 / 11.8 ms (1.28×) |
| `sort_throughput` | 15.2 / 19.7 KiB | 16.00 / **4.88 MiB** (-70%) | 48.6 / 65.3 ms (1.34×) | 46.2 / 58.0 ms (1.26×) |
| `scope_churn` | 14.1 / 17.2 KiB | 16.00 / **2.25 MiB** (-86%) | 156.5 / **1.9 ms (0.01×)** | 115.3 / **1.3 ms (0.01×)** |
| `sorting` | 75.1 / 100.5 KiB | 12.81 / **1.50 MiB** (-88%) | 485.0 / **452.0 ms (0.93×)** | 127.4 / 152.0 ms (1.19×) |
| `sieve` | 17.7 / 20.7 KiB | 16.00 / **1.25 MiB** (-92%) | 3.0 / **2.0 ms (0.66×)** | 1.1 / 1.2 ms (1.03×) |

![Wasm64 V8 Runtime](charts/runtime_v8_w64.svg)
![Wasm64 Wasmtime Runtime](charts/runtime_wasmtime_w64.svg)
![Wasm64 Grown Linear Memory](charts/memory_w64.svg)
![Wasm64 Module Size](charts/module_size_w64.svg)

---

## Phase 3 Custom Page Sizes (`--wasm-custom-page-sizes`, Wasmtime 50)

Comparing hardened `--wasm-multi-memory` (64 KiB pages) against `--wasm-multi-memory --wasm-custom-page-sizes` (`(pagesize 1)` byte-granular data banks) on Wasmtime 50 (`-O2`, 16 MiB cap, `memory 0` = 1.00 MiB initial):

| Workload | Grown Mem (64 KiB) | Grown Mem (`pagesize 1`) | Exact Savings | W32 Time 64 KiB / 1 B | W64 Time 64 KiB / 1 B |
| --- | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | 10.688 MiB | 10.688 MiB | 0.0 KiB | 8.4 / 9.5 ms | 16.9 / 18.9 ms |
| `asymmetric_skew` | 11.938 MiB | **11.002 MiB** | **-958.1 KiB** | 6.9 / 8.4 ms | 8.6 / 14.2 ms |
| `lockstep_growth` | 9.000 MiB | 9.000 MiB | 0.0 KiB | 5.8 / 6.8 ms | 13.5 / 12.3 ms |
| `sort_throughput` | 4.875 MiB | 4.875 MiB | 0.0 KiB | 27.7 / 41.1 ms | 39.1 / 46.6 ms |
| `scope_churn` | 2.250 MiB | 2.250 MiB | 0.0 KiB | 0.9 / 0.9 ms | 1.1 / 1.0 ms |
| `sorting` | 1.500 MiB | **1.288 MiB** | **-216.7 KiB** | 81.2 / 163.6 ms | 133.0 / 165.6 ms |
| `sieve` | 1.250 MiB | **1.188 MiB** | **-63.9 KiB** | 0.6 / 0.7 ms | 0.7 / 1.4 ms |

> Note: After Round 2 eliminates the uninlined `br_table` call overhead on `sorting` (`747.4 → 81.2 ms` on 64 KiB W32), Wasmtime 50's `(pagesize 1)` explicit bounds-check cost becomes visible on Wasm32 (`163.6 ms`, matching Wasm64's `165.6 ms`) because non-64 KiB memories cannot use 4 GiB Spectre guard pages — still **5.0× faster** than Round 1's `826.5 ms` while saving 216.7 KiB–958.1 KiB on skewed workloads.

![Phase 3 Custom Page Sizes on Wasmtime 50](charts/custom_page_sizes_wasmtime.svg)

---

## Concrete Pros & Cons (Updated Round 2)

### Pros
- **Near-1.0× tight-loop parity on BOTH V8 and Wasmtime 50:** Inline small-`K` dispatch + loop bank specialization crushes Round 1's `5.77×–6.53×` Cranelift and `2.45×–2.87×` V8 slowdowns down to **`1.00×` W32 / `1.19×` W64 on Wasmtime** and **`1.05×` W32 / `0.93×` W64 on V8** on `sorting`, **`1.25×–1.34×`** on `sort_throughput`, and **`0.01×–0.03×`** (>100× speedup) on `scope_churn` via bulk `memory.fill`. Across all 7 workloads × 2 engines × 2 widths, every single ratio is now **`<= 1.51×`** (median `1.25×` Wasmtime, `1.23×` V8).
- **Zero-profile 82k-LOC `goosew` self-hosting on BOTH V8 and Wasmtime 50:** Lazy empty-array open + overflow spillover bank `K` lets `selfhost/main.goose` (`R = 1,021` regions) compile and pass both `compile_squares` (SHA-256 bit-exact) and `check_selfhost` (82k LOC `--check`) under default `K = 96` on V8 (`95.7 ms` / `2.74 s`, `430 MiB` RSS), Wasmtime 50 64 KiB (`1.4 ms` / `2.34 s`), and Wasmtime 50 Phase 3 `(pagesize 1)` (`1.5 ms` / `2.39 s`) — with **zero `--wasm-region-profile`** where equal fixed regions trap.
- **True zero-copy pointer stability under extreme skew + 44%–92% lower grown memory:** Pinned references and slices (`live_aliases`) never move when banks grow, `asymmetric_skew` fits in 11.94 MiB (11.00 MiB with `(pagesize 1)`) where fixed regions trap under 16 MiB, and passing baseline workloads drop from 12.81–16.00 MiB down to 1.25–9.00 MiB.
- **100.0% full conformance (`-O0` & `-O2`, Wasm32 & Wasm64) with Phase 3 `(pagesize 1)`:** **4,797 / 4,797** on both Wasm32 and Wasm64 (plus **2,384 / 2,384** overflow stress at `K = 4`), and **4,773 / 4,797 (99.5%)** on standard 64 KiB pages.
- **Zero host protocol changes (for standard 64 KiB pages):** Internal module-side staging means `scripts/run_wasm.mjs` runs multi-memory modules unchanged, including `write_file`/`read_file`, `print`, and `abort` on virtual slices.

### Cons
- **Modest binary size growth for loop-specialized small-`K` modules:** Specializing loops over `0..K` (`K <= 16`) adds `+2.4` to `+4.5 KiB` on small workloads and `+25.3 KiB` (`72.8 → 98.1 KiB`) on `examples/sorting.goose` (large modules like 82k-LOC `selfhost/main.goose` stay compact at `9.29 MiB` because specialization is gated to `K <= 16` and `<= 512` functions).
- **Per-slot virtual ceiling on overflow bank `K`:** When live non-empty regions exceed `K - 1`, overflow regions share bank `K` in fixed stride slots (`clamp((bank_max * 3 / 4) / (R - K + 1), 64 KiB, 16 MiB)`). Very large active arrays stay in dedicated banks `1..K-1`, while an overflow slot exceeding its stride traps cleanly with `"data region exhausted"`.
- **64 KiB minimum page granularity on standard Wasm 3.0 engines:** Without Phase 3 `--wasm-custom-page-sizes` (currently Wasmtime 50 only; not yet shipped in V8), each touched tiny bank commits at least 64 KiB, causing 12 extreme `maximum_pages = 2` conformance tests per level to exhaust their 128 KiB cap when 2+ banks are live alongside `memory 0`. On Wasmtime 50, `(pagesize 1)` also disables 4 GiB Spectre guard pages on Wasm32 banks (`163.6 ms` vs `81.2 ms` on `sorting`).
- **Wasm32 per-bank virtual address ceiling:** Dynamic tag shifting (`SHIFT = 31 - ceil(log2(K + 1))`) limits each Wasm32 bank to 16 MiB at `K = 96` (or 64 MiB at `K = 16`). Wasm64 removes this ceiling (4 GiB/bank at `SHIFT = 32`, or 256 TiB/bank at `SHIFT = 48`).
- **No physical page shrinkage on scope exit:** Banks and overflow slots are immediately reused across scopes (`scope_churn` stays flat at 2.25 MiB across 40×1 MiB scopes), but Wasm `memory.grow` has no `memory.shrink` / `memory.discard` instruction yet, so a bank's peak grown size remains committed until instance teardown.

---

## Reproduction

```sh
# 1. Rebuild compiler and Rust Wasmtime 50 host
RUSTUP_TOOLCHAIN=1.97.1 cargo build --release --manifest-path host/rust/Cargo.toml
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8

# 2. Run unit & SHA-256 identity tests (12/12)
python3 -m unittest -v tests/test_wasm_multi_memory.py

# 3. Run the shared benchmark suite and regenerate Wasm32/Wasm64 charts
python3 "$KIT/run_suite.py" --repo "$PWD" \
  --baseline-compiler /path/to/main/goosew \
  --candidate-compiler "$PWD/build/dev/bin/goosew" \
  --candidate-flags=--wasm-multi-memory \
  --candidate-label "Wasm 3.0 Multi-Memory Pool (Hardened)" \
  --widths 32,64 --engines v8,wasmtime --samples 5 \
  --output-dir bench/results/2026-12-21/wasm-multi-memory-pool
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-multi-memory-pool/results.json \
  --out-dir bench/results/2026-12-21/wasm-multi-memory-pool/charts --width 32 --color "#9972f5"
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-multi-memory-pool/results.json \
  --out-dir bench/results/2026-12-21/wasm-multi-memory-pool/charts --width 64 --color "#9972f5"

# 4. Run Tier-2 82k-LOC self-hosting evaluation (zero --wasm-region-profile)
python3 "$KIT/selfhost_eval.py" --repo "$PWD" \
  --compiler "$PWD/build/dev/bin/goosew" \
  --flags=--wasm-multi-memory \
  --label "Wasm 3.0 Multi-Memory Pool (Hardened, K=96)" \
  --max-pages 262144 --engines v8,wasmtime \
  --output bench/results/2026-12-21/wasm-multi-memory-pool/selfhost_eval.json
```
