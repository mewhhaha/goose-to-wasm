# Compiler-Native Wasm 3.0 Pooled Multi-Memory Data Stacks (`--wasm-multi-memory`)

**Date:** 2026-12-21  
**Branch:** `experiment/wasm-multi-memory-pool` (base `main` at `2dae2135dff11920b69ec86ad971967a9bc26a50`)  
**Scope:** PR 3 of 4 experimental Goose data-stack architectures — compiler-native Wasm 3.0 multi-memory bank pool (`--wasm-multi-memory`, `--wasm-multi-memory-count N`) plus opt-in Wasm Phase 3 1-byte custom page sizes (`--wasm-custom-page-sizes`) directly inside `selfhost/` (no post-link rewriter).

---

## Architecture Summary

1. **`1 + K` Wasm memories (`K = min(R, --wasm-multi-memory-count)`, default cap `96`):**
   - `memory 0` (standard 64 KiB pages): static data, activation frames, array control headers, bank metadata, runtime free-bank stack, and a static 16 KiB (4 KiB for tiny budgets) host I/O staging buffer.
   - `memory 1..K`: independent data-stack banks starting at **0 initial pages** (0 bytes) and growing on demand independently. Default cap `96` stays strictly under Wasmtime 50's 100-memory module limit while V8 users can raise `--wasm-multi-memory-count` up to `4096`.
   - Global 12 (`$mm_grown_bytes`, `i64`) enforces the combined `--wasm-max-pages * 65536` byte budget across all `1 + K` memories.
   - Exported `goose.grown_bytes() -> i64` returns the exact sum of grown bytes across `memory 0..K`.
2. **Tagged virtual addresses & zero-dispatch `memory 0` bypass:**
   - `va >= 0` (sign bit 0): direct `memory 0` access — activation frames, control headers (`wc_load`/`wc_store`), compiler metadata, and SROA frame spills bypass bank dispatch completely.
   - `va < 0` (sign bit 1): virtual bank address `(1 << SIGN_BIT) | (bank << SHIFT) | off`.
     - **Wasm64:** `SHIFT = 32` (up to 4 GiB per bank, or `SHIFT = 48` if `--wasm-max-pages > 65535`).
     - **Wasm32:** dynamic `SHIFT = 31 - ceil(log2(K + 1))` (e.g., 64 MiB/bank for `K = 16`, 16 MiB/bank for `K = 96`).
   - Region open pops a free bank from `memory 0` (zero `memory.grow` on open; traps `"multi-memory bank pool exhausted"` if empty). Scope exit resets the cursor and returns the bank to the pool for immediate reuse.
   - Bulk operations use direct `memory.copy $b $b` (and direct `memory.copy $d $s` when `K <= 4`), falling back to O(K) chunked staging through `memory 0` for cross-bank copies when `K > 4`. Host I/O (`goose.write`, `goose.abort`, `goose.reserve`, and slice/ref `env` imports) stages virtual pointers internally so `scripts/run_wasm.mjs` needs zero changes.
3. **Phase 3 `--wasm-custom-page-sizes` (`(pagesize 1)` on Wasmtime 50):**
   - Emits Phase 3 custom-page-size memory limits (`0x09` for Wasm32, `0x0d` for Wasm64, `log2 = 0` → 1-byte pages) for data-stack banks `1..K` while keeping `memory 0` at 64 KiB pages.
   - Growth policy uses 64-byte geometric doubling up to 64 KiB (shrinking tiny 128-byte arrays from 64 KiB to 128 B exact in 2 grows), then 64 KiB increments, clamped to the shared budget.

---

## Pinned Test & Benchmark Environment

- **Host:** Linux x86_64 (16 CPUs)
- **Baseline compiler:** `/home/jacobt/src/goose-to-wasm/build/dev/bin/goosew` (`main` @ `2dae2135`)
- **Candidate compiler:** `build/dev/bin/goosew` (`experiment/wasm-multi-memory-pool`)
- **Engines:**
  - **V8:** `14.6.202.34-node.28` via Node `v26.7.0` (`scripts/run_wasm.mjs`)
  - **Wasmtime:** `50.0.1` via `host/rust/target/release/goose-wasmtime --no-cache` (Cranelift speed; `wasm_multi_memory = true`, `wasm_custom_page_sizes = true`) and Python `wasmtime==50.0.1` (`scripts/run_wasmtime.py`) for exact `goose.grown_bytes()` queries
- **Settings:** `-O2`, tight budget `--wasm-max-pages 256` (16 MiB cap; roomy baseline reference `--wasm-max-pages 4096` = 256 MiB when baseline traps at 16 MiB), 5 interleaved samples per workload/engine/width; median `_start` time reported.

### Verification Summary

- **Default flag-off SHA-256 byte-identity:** 8/8 exact matches across `examples/sorting.goose` & `examples/sieve.goose`, `-O0` & `-O2`, Wasm32 & Wasm64.
- **Unit suite (`tests/test_wasm_multi_memory.py`):** **11 / 11 passed** across V8 and Wasmtime 50, Wasm32 and Wasm64 (covering `live_aliases`, `asymmetric_skew`, `lockstep_growth`, `scope_churn`, cross-bank copy, 30-scope bank reuse, pool exhaustion trap, cross-bank budget enforcement, virtual-slice host I/O + `abort`, CLI validation, and Phase 3 `(pagesize 1)` memory reduction).
- **Full `wasm-direct` conformance suite (`tests/conformance.py`, `-O2`, Wasmtime 50, 2,384 rows):**
  - `--wasm-multi-memory` (64 KiB pages): **2,372 / 2,384 passed (99.5%)** on both Wasm32 and Wasm64. All 12 failures are `maximum_pages = 2` (128 KiB) temporary-region-retirement fixtures where `memory 0` (64 KiB) + 2 simultaneous 64 KiB banks (128 KiB) physically require 192 KiB > 128 KiB.
  - `--wasm-multi-memory --wasm-custom-page-sizes` (`(pagesize 1)`): **2,384 / 2,384 passed (100.0%, 0 failures)** on both Wasm32 and Wasm64!

---

## Benchmark Results: Fixed Regions vs Wasm 3.0 Multi-Memory Pool (64 KiB Pages)

`*` denotes baseline fixed regions trapped under the 16 MiB budget; baseline time is from the 256 MiB roomy reference run.

### Wasm32 (`-O2`, 16 MiB cap)

| Workload | Size Base / Cand | Grown Mem Base / Cand | V8 Base / Cand (Ratio) | Wasmtime Base / Cand (Ratio) |
| --- | ---: | ---: | ---: | ---: |
| `live_aliases` | 15.5 / 17.2 KiB | **TRAP** / **10.69 MiB** | 17.7* / 26.5 ms (1.50×) | 5.9* / 9.6 ms (1.62×) |
| `asymmetric_skew` | 9.1 / 10.3 KiB | **TRAP** / **11.94 MiB** | 12.6* / 20.3 ms (1.61×) | 4.9* / 11.6 ms (2.38×) |
| `lockstep_growth` | 2.9 / 4.9 KiB | 16.00 / **9.00 MiB** (-44%) | 14.0 / 25.0 ms (1.79×) | 8.6 / 13.5 ms (1.57×) |
| `sort_throughput` | 15.1 / 16.9 KiB | 16.00 / **4.88 MiB** (-70%) | 47.4 / 90.9 ms (1.92×) | 37.4 / 115.2 ms (3.08×) |
| `scope_churn` | 14.0 / 16.1 KiB | 16.00 / **2.25 MiB** (-86%) | 191.3 / 269.9 ms (1.41×) | 39.5 / 147.1 ms (3.72×) |
| `sorting` | 72.8 / **71.1 KiB** | 12.81 / **1.50 MiB** (-88%) | 388.7 / 951.5 ms (2.45×) | 96.0 / 627.0 ms (6.53×) |
| `sieve` | 17.3 / 18.9 KiB | 16.00 / **1.25 MiB** (-92%) | 3.0 / 5.0 ms (1.65×) | 0.7 / 1.9 ms (2.80×) |

![Wasm32 V8 Runtime](charts/runtime_v8_w32.svg)
![Wasm32 Wasmtime Runtime](charts/runtime_wasmtime_w32.svg)
![Wasm32 Grown Linear Memory](charts/memory_w32.svg)
![Wasm32 Module Size](charts/module_size_w32.svg)

### Wasm64 (`--wasm-memory64 -O2`, 16 MiB cap)

| Workload | Size Base / Cand | Grown Mem Base / Cand | V8 Base / Cand (Ratio) | Wasmtime Base / Cand (Ratio) |
| --- | ---: | ---: | ---: | ---: |
| `live_aliases` | 15.6 / 17.5 KiB | **TRAP** / **10.69 MiB** | 21.1* / **19.0 ms (0.90×)** | 10.9* / 15.5 ms (1.43×) |
| `asymmetric_skew` | 9.1 / 10.8 KiB | **TRAP** / **11.94 MiB** | 16.7* / **16.5 ms (0.99×)** | 8.7* / 16.7 ms (1.92×) |
| `lockstep_growth` | 2.9 / 5.2 KiB | 16.00 / **9.00 MiB** (-44%) | 16.3 / 29.0 ms (1.78×) | 9.1 / 15.4 ms (1.69×) |
| `sort_throughput` | 15.2 / 17.2 KiB | 16.00 / **4.88 MiB** (-70%) | 46.7 / 87.0 ms (1.86×) | 44.7 / 110.2 ms (2.46×) |
| `scope_churn` | 14.1 / 16.4 KiB | 16.00 / **2.25 MiB** (-86%) | 191.6 / 286.6 ms (1.50×) | 111.4 / 156.0 ms (1.40×) |
| `sorting` | 75.1 / **73.4 KiB** | 12.81 / **1.50 MiB** (-88%) | 358.7 / 1031.1 ms (2.87×) | 124.1 / 715.6 ms (5.77×) |
| `sieve` | 17.7 / 19.5 KiB | 16.00 / **1.25 MiB** (-92%) | 2.7 / 5.2 ms (1.93×) | 1.1 / 1.7 ms (1.53×) |

![Wasm64 V8 Runtime](charts/runtime_v8_w64.svg)
![Wasm64 Wasmtime Runtime](charts/runtime_wasmtime_w64.svg)
![Wasm64 Grown Linear Memory](charts/memory_w64.svg)
![Wasm64 Module Size](charts/module_size_w64.svg)

---

## Phase 3 Custom Page Sizes (`--wasm-custom-page-sizes`, Wasmtime 50)

Comparing `--wasm-multi-memory` (64 KiB pages) against `--wasm-multi-memory --wasm-custom-page-sizes` (`(pagesize 1)` byte-granular data banks) on Wasmtime 50 (`-O2`, 16 MiB cap, `memory 0` = 1.00 MiB initial):

| Workload | Grown Mem (64 KiB) | Grown Mem (`pagesize 1`) | Exact Savings | W32 Time 64 KiB / 1 B | W64 Time 64 KiB / 1 B |
| --- | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | 10.688 MiB | 10.688 MiB | 0.0 KiB | 13.8 / 18.1 ms | 11.5 / 11.0 ms |
| `asymmetric_skew` | 11.938 MiB | **11.002 MiB** | **-958.1 KiB** | 9.2 / 10.9 ms | 16.6 / 14.7 ms |
| `lockstep_growth` | 9.000 MiB | 9.000 MiB | 0.0 KiB | 9.9 / 10.0 ms | 11.5 / 14.8 ms |
| `sort_throughput` | 4.875 MiB | 4.875 MiB | 0.0 KiB | 114.2 / 95.6 ms | 112.5 / 118.7 ms |
| `scope_churn` | 2.250 MiB | 2.250 MiB | 0.0 KiB | 127.9 / 153.0 ms | 153.8 / 176.2 ms |
| `sorting` | 1.500 MiB | **1.288 MiB** | **-216.7 KiB** | 747.4 / 826.5 ms | 714.8 / 677.5 ms |
| `sieve` | 1.250 MiB | **1.188 MiB** | **-63.9 KiB** | 1.9 / 1.4 ms | 1.9 / 2.1 ms |

![Phase 3 Custom Page Sizes on Wasmtime 50](charts/custom_page_sizes_wasmtime.svg)

---

## Concrete Pros & Cons

### Pros
- **True zero-copy pointer stability under extreme skew:** Pinned references and slices (`live_aliases`) never move when banks grow, and `asymmetric_skew` (1×10 MiB + 15×128 B) fits comfortably inside a 16 MiB cap (11.94 MiB with 64 KiB pages; **11.00 MiB** with Phase 3 `(pagesize 1)`) where fixed regions trap.
- **44%–92% lower grown linear memory:** Every data bank starts at 0 bytes and grows only on demand; across the 5 passing baseline workloads, grown linear memory drops from 12.81–16.00 MiB down to 1.25–9.00 MiB.
- **Dramatically faster than post-link rewriting:** Keeping activation frames, control headers, metadata, and SROA spills directly on `memory 0` cuts the old 6.3×–11.3× rewriter overhead down to **0.90×–2.87× on V8** (median 1.65× W32, 1.78× W64; actually **faster** than 256 MiB baseline on Wasm64 V8 `live_aliases` and `asymmetric_skew`!) and **1.40×–3.72×** on Wasmtime outside the tight element-access loop in `sorting`.
- **Negligible binary bloat:** Emitted `.wasm` size changes by `-2.3%` (`sorting` shrinks by 1.7 KiB) to `+2.3 KiB` across all workloads thanks to `K = min(R, cap)` sizing and O(K) chunked staging.
- **Zero host protocol changes (for standard 64 KiB pages):** Internal module-side staging means `scripts/run_wasm.mjs` runs multi-memory modules unchanged, including `write_file`/`read_file`, `print`, and `abort` on virtual slices.
- **Phase 3 `(pagesize 1)` unlocks 100.0% conformance (2,384/2,384) and eliminates small-bank rounding waste:** Saves 958.1 KiB on `asymmetric_skew`, 216.7 KiB on `sorting`, and 63.9 KiB on `sieve`, and passes all 12 tiny `maximum_pages = 2` conformance fixtures on Wasmtime 50.

### Cons
- **Per-access bank dispatch overhead in tight scalar-element loops:** Because Wasm has no dynamic `memidx` operand, every virtual-pointer element load/store dispatches through a `br_table` helper. On tight array-index kernels like `examples/sorting.goose`, this costs **2.45×–2.87× on V8** and **5.77×–6.53× on Wasmtime** (Cranelift does not inline across `br_table` as aggressively as TurboFan, and fixed-size SIMD vector copy/clear is disabled for virtual addresses).
- **Engine module-memory limits:** Wasmtime 50 enforces a 100-memory cap per module (`--wasm-multi-memory-count` defaults to `96` to stay safe). Programs needing >96 simultaneously live distinct data stacks must raise the cap on V8 or fall back to another data-stack architecture on Wasmtime.
- **64 KiB minimum page granularity on standard Wasm 3.0 engines:** Without Phase 3 `--wasm-custom-page-sizes` (currently Wasmtime 50 only; not yet shipped in V8), each touched tiny bank commits at least 64 KiB, causing 12 extreme `maximum_pages = 2` conformance tests to exhaust their 128 KiB cap when 2+ banks are live alongside `memory 0`.
- **Wasm32 per-bank virtual address ceiling:** Dynamic tag shifting (`SHIFT = 31 - ceil(log2(K + 1))`) limits each Wasm32 bank to 16 MiB at `K = 96` (or 64 MiB at `K = 16`). Wasm64 removes this ceiling (4 GiB/bank at `SHIFT = 32`).
- **No physical page shrinkage on scope exit:** Banks are immediately reused across scopes (`scope_churn` stays flat at 2.25 MiB across 40×1 MiB scopes), but Wasm `memory.grow` has no `memory.shrink` / `memory.discard` instruction yet, so a bank's peak grown size remains committed until instance teardown.

---

## Reproduction

```sh
# 1. Rebuild compiler and Rust Wasmtime 50 host
RUSTUP_TOOLCHAIN=1.99.1 cargo build --release --manifest-path host/rust/Cargo.toml
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8

# 2. Run unit & SHA-256 identity tests
python3 -m unittest -v tests/test_wasm_multi_memory.py

# 3. Run the shared benchmark suite and regenerate Wasm32/Wasm64 charts
python3 "$KIT/run_suite.py" --repo "$PWD" \
  --baseline-compiler /path/to/main/goosew \
  --candidate-compiler "$PWD/build/dev/bin/goosew" \
  --candidate-flags=--wasm-multi-memory \
  --candidate-label "Wasm 3.0 Multi-Memory Pool" \
  --widths 32,64 --engines v8,wasmtime --samples 5 \
  --output-dir bench/results/2026-12-21/wasm-multi-memory-pool
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-multi-memory-pool/results.json \
  --out-dir bench/results/2026-12-21/wasm-multi-memory-pool/charts --width 32 --color "#9972f5"
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-multi-memory-pool/results.json \
  --out-dir bench/results/2026-12-21/wasm-multi-memory-pool/charts --width 64 --color "#9972f5"
```
