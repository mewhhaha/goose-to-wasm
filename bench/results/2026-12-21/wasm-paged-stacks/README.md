# Software MMU (`--wasm-paged-stacks`) — Experimental Benchmark Report

**Date:** 2026-12-21  
**Branch:** `experiment/wasm-paged-stacks` (based on `main` `2dae2135dff11920b69ec86ad971967a9bc26a50`)  
**Flag:** `--wasm-paged-stacks` (opt-in; default flag-off Wasm32 & Wasm64 output is 100% SHA-256 byte-identical to `main`)

## Architecture Summary

`--wasm-paged-stacks` replaces fixed physical region partitions with a module-internal **Software MMU** over `memory 0` backed by a shared pool of **64 KiB physical pages**:

- **Zero host runner changes:** Standard exported `memory 0` and existing `goose.*` / `env.*` imports work unchanged across Node (V8) and Wasmtime (`goose-wasmtime`). Host I/O (`goose.write`, `goose.abort`, `os::write_stdout`, `os::read_file`, etc.) is wrapped inside the emitted module.
- **Sign-bit virtual address tagging (`va >= 0` vs `va < 0`):**
  - `va >= 0`: identity-mapped physical memory (static data, MMU descriptors, activation frames, owner control headers) — direct `memory 0` loads/stores with zero translation overhead.
  - `va < 0`: virtual data-stack address.
    - **Wasm64 (`--wasm-memory64`):** `va = (1 << 63) | (stack_id << 32) | offset` (up to 1 GiB per stack via a single lazily allocated 64 KiB page-table page).
    - **Wasm32:** `shift` selected dynamically in `16..30` from `R` (`va = 0x80000000 | (stack_id << shift) | offset`), with `--wasm-max-pages <= 32768` (2 GiB physical cap).
- **Branchless 1-page inline fast path & O(1) page recycling:** Each stack has an 8-word descriptor in static memory. Opening a stack grows **0** physical pages; a 1-page stack (`<= 64 KiB`) stores its physical page number inline in descriptor word 5 with `pt_phys_addr = &desc[5]`, avoiding any page-table page allocation while keeping translation branchless. Larger stacks lazily pop a 64 KiB page-table page from the intrusive free-page stack (`global 5`). Scope exit (`cg_restore_regions`) and `os::trim_memory()` push freed data and page-table pages straight back onto `global 5` in O(1) per page, and `os::trim_memory()` returns `true`.
- **Soundness across all Goose constructs:** Multi-byte loads/stores check `(va & 0xffff) > 65536 - width` and dispatch cross-page straddles to byte-wise helpers; `copy`/`fill` chunk across 64 KiB pages using native `memory.copy` / `memory.fill` (overlap-safe forward and backward).

## Methodology & Pinned Environment

- **Host:** `Linux-7.3.9-1-cachyos-x86_64-with-glibc2.44` (x86_64, 16 CPUs)
- **Engines:**
  - **V8:** Node `v26.7.0` via `scripts/run_wasm.mjs --timing-json`
  - **Wasmtime:** `host/rust/target/release/goose-wasmtime --no-cache --timing-json` (Wasmtime 50)
- **Compilers:**
  - **Baseline:** `main` (`2dae2135dff11920b69ec86ad971967a9bc26a50`) built via `scripts/bootstrap.py`
  - **Candidate:** `experiment/wasm-paged-stacks` built cleanly via `scripts/bootstrap.py --build-dir build/dev --jobs 8`, invoked with `-O2 --wasm-paged-stacks`
- **Arms & Sampling:** 5 interleaved paired samples per `(workload, width, engine)`, reporting median `_start()` execution time (`start_ms_median`), total grown linear memory measured via V8 `memory.buffer.byteLength`, and emitted `.wasm` size:
  - **Baseline (16 MiB budget):** `--wasm-max-pages 256`
  - **Baseline (256 MiB roomy reference):** `--wasm-max-pages 4096`
  - **Candidate (16 MiB budget):** `--wasm-max-pages 256 --wasm-paged-stacks`

### Default Flag-Off Byte Identity

Compiling without `--wasm-paged-stacks` produces byte-identical `.wasm` modules against `main`:

| Example | Width | SHA-256 (Baseline == Candidate) |
| --- | --- | --- |
| `examples/sorting.goose` | Wasm32 | `9a5b738108587309998e4d5f9f20fbcad31ae1163ad8aae04cee4e508a367709` |
| `examples/sorting.goose` | Wasm64 | `0de390437fc1c07a8dbdcd79d48a00cfc862797ce0c27a54324f37dd2f899e4c` |
| `examples/sieve.goose` | Wasm32 | `05eff5456c45c583fd728df754a28acb7dcf981bb1dfda76dd029a58176210af` |
| `examples/sieve.goose` | Wasm64 | `0ed044e56379362eab396cd21ca8826498de685ade6143aeabeda149b390404c` |

## Results

### Wasm32

| Workload | V8 Base 16 MiB | V8 Cand 16 MiB | V8 Roomy 256 MiB | Wasmtime Base 16 MiB | Wasmtime Cand 16 MiB | Wasmtime Roomy 256 MiB | Grown MiB (B16 / R256 / C16) | Module Size B / C (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | **TRAP** | 22.25 ms | 15.85 ms | **TRAP** | 16.98 ms | 8.35 ms | TRAP / 256.00 / **10.38** | 15,912 / 18,073 |
| `asymmetric_skew` | **TRAP** | 18.62 ms | 9.07 ms | **TRAP** | 11.34 ms | 5.06 ms | TRAP / 256.00 / **11.50** | 9,293 / 9,891 |
| `lockstep_growth` | 10.60 ms | 21.81 ms | 10.08 ms | 6.06 ms | 13.17 ms | 5.87 ms | 16.00 / 256.00 / **8.75** | 2,986 / 5,065 |
| `sort_throughput` | 34.14 ms | 73.25 ms | 32.16 ms | 37.48 ms | 107.13 ms | 42.88 ms | 16.00 / 256.00 / **4.50** | 15,435 / 17,786 |
| `scope_churn` | 236.91 ms | 1.31 ms | 189.10 ms | 31.37 ms | 1.47 ms | 49.40 ms | 16.00 / 256.00 / **1.88** | 14,368 / 16,571 |
| `sorting` | 385.12 ms | 1294.06 ms | 382.45 ms | 122.70 ms | 1172.44 ms | 106.92 ms | 12.81 / 204.81 / **1.06** | 74,570 / 75,665 |
| `sieve` | 2.62 ms | 3.81 ms | 2.46 ms | 0.73 ms | 1.16 ms | 1.00 ms | 16.00 / 256.00 / **1.00** | 17,758 / 19,913 |

![Wasm32 V8 Runtime](charts/runtime_v8_w32.svg)
![Wasm32 Wasmtime Runtime](charts/runtime_wasmtime_w32.svg)
![Wasm32 Grown Linear Memory](charts/memory_w32.svg)
![Wasm32 Module Size](charts/module_size_w32.svg)

### Wasm64 (`--wasm-memory64`)

| Workload | V8 Base 16 MiB | V8 Cand 16 MiB | V8 Roomy 256 MiB | Wasmtime Base 16 MiB | Wasmtime Cand 16 MiB | Wasmtime Roomy 256 MiB | Grown MiB (B16 / R256 / C16) | Module Size B / C (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | **TRAP** | 23.60 ms | 22.86 ms | **TRAP** | 22.36 ms | 12.57 ms | TRAP / 256.00 / **10.38** | 15,981 / 18,430 |
| `asymmetric_skew` | **TRAP** | 18.89 ms | 13.56 ms | **TRAP** | 15.26 ms | 5.82 ms | TRAP / 256.00 / **11.50** | 9,354 / 10,160 |
| `lockstep_growth` | 13.39 ms | 22.62 ms | 11.92 ms | 7.90 ms | 18.76 ms | 7.70 ms | 16.00 / 256.00 / **8.75** | 3,012 / 5,378 |
| `sort_throughput` | 31.72 ms | 81.75 ms | 31.04 ms | 52.08 ms | 131.60 ms | 46.83 ms | 16.00 / 256.00 / **4.50** | 15,514 / 18,163 |
| `scope_churn` | 226.12 ms | 1.77 ms | 219.68 ms | 111.98 ms | 1.46 ms | 97.33 ms | 16.00 / 256.00 / **1.88** | 14,480 / 16,991 |
| `sorting` | 464.59 ms | 1417.45 ms | 503.92 ms | 138.73 ms | 1508.04 ms | 174.72 ms | 12.81 / 204.81 / **1.06** | 76,871 / 78,252 |
| `sieve` | 3.61 ms | 3.26 ms | 2.33 ms | 1.39 ms | 2.92 ms | 1.37 ms | 16.00 / 256.00 / **1.00** | 18,090 / 20,539 |

![Wasm64 V8 Runtime](charts/runtime_v8_w64.svg)
![Wasm64 Wasmtime Runtime](charts/runtime_wasmtime_w64.svg)
![Wasm64 Grown Linear Memory](charts/memory_w64.svg)
![Wasm64 Module Size](charts/module_size_w64.svg)

> **Note on `scope_churn` runtime:** Beyond O(1) 64 KiB page recycling (keeping grown memory at 1.88 MiB across 40 × 1 MiB allocations), `--wasm-paged-stacks` also enables the bulk `MMU_FILL` path on `resize()` even for small modules where baseline's `p.wasm_outline` threshold is off, replacing 40M scalar byte stores with 640 native 64 KiB `memory.fill` chunks.

## Verification Summary

- **Unit tests (`tests/test_wasm_paged_stacks.py`):** 8/8 passed on both Wasm32 and Wasm64, both V8 and Wasmtime (default-off SHA-256 identity, `live_aliases`, `asymmetric_skew`, `lockstep_growth`, `scope_churn` + `trim_memory`, cross-page odd-struct straddle + overlapping copy, memory exhaustion trap + Wasm32 2 GiB cap, >64 KiB host I/O).
- **Conformance (`tests/conformance.py --targets wasm-direct` at `-O0` & `-O2`):**
  - `corpus/contracts/`: **2,690 / 2,712** passed on both Wasm32 and Wasm64 (0 failures excluding `--wasm-max-pages 2` micro-budget tests).
  - Full `wasm-direct` suite: **4,775 / 4,797** passed on both Wasm32 and Wasm64 (0 failures excluding the 11 × `{-O0,-O2}` `--wasm-max-pages 2` micro-budget contracts).

## Pros & Cons

### Pros
1. **Eliminates fixed-partition fragmentation on both Wasm32 and Wasm64:** `live_aliases` (10.38 MiB) and `asymmetric_skew` (11.50 MiB) both pass comfortably under a 16 MiB cap where baseline fixed regions trap, using **22–25× less grown linear memory** than the 256 MiB roomy baseline.
2. **True O(1) page recycling & working `os::trim_memory()`:** `scope_churn` (40 × 1 MiB transient allocations) stays at **1.88 MiB** grown (vs 16–256 MiB), `sorting` uses **1.06 MiB** (vs 12.81–204.81 MiB), and `sieve` uses **1.00 MiB** (vs 16–256 MiB).
3. **Zero host ABI / runner modifications & universal engine support:** Runs on unmodified V8 (Node) and Wasmtime (`goose-wasmtime`) over standard single `memory 0`, preserving pointer/slice stability across growth without relocation or forwarding tables.
4. **Compact module size overhead:** Only **+0.6–2.6 KiB** per module (~1.1 KiB on `sorting`, ~2.1–2.5 KiB on smaller modules).
5. **High conformance coverage:** 4,775 / 4,775 (100%) on all `wasm-direct` conformance rows above micro-page limits, and uncovered a real latent inlined-block multi-return region lifetime issue on `variable_mode_enums.goose`.

### Cons
1. **Significant software-translation runtime overhead on fine-grained memory loops:** Every general pointer load/store goes through the MMU helper (`va >= 0` check, straddle check, descriptor + page-table double indirection). This costs **~2.1–2.9×** on `sort_throughput` (V8 & Wasmtime), **~3.1–3.4×** on `sorting` under V8, and **~9.6–10.9×** on `sorting` under Wasmtime (where Cranelift does not inline the cross-function MMU helper calls into tight string-comparison/struct-swap loops).
2. **64 KiB minimum physical granularity per live non-empty stack:** Under extreme micro-budgets such as `--wasm-max-pages 2` (128 KiB total linear memory, leaving only one 64 KiB physical page above static/stack storage), programs with 2–4 simultaneously live tiny arrays exhaust physical pages (the 11 `maximum_pages=2` contracts in `corpus/contracts/temporary-*`).
3. **Wasm32 virtual address-space cap:** Tagging bit 31 caps Wasm32 physical memory at `--wasm-max-pages <= 32768` (2 GiB) and divides the upper 2 GiB virtual space dynamically by `R` (shrinking per-stack virtual ceiling when `R` is large). Wasm64 has no such constraint.
4. **Small page-table page overhead for multi-page stacks:** Stacks exceeding 64 KiB allocate one 64 KiB page-table page (16,384 entries = up to 1 GiB virtual), which is negligible for multi-MiB arrays (~0.6% at 10 MiB) but adds 64 KiB when a stack crosses from 64 KiB to 64 KiB + 1 byte.

## Reproduction

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8
GOOSE_COMPILER=$PWD/build/dev/bin/goosew python3 -m unittest -v tests/test_wasm_paged_stacks.py
python3 "$KIT/run_suite.py" --repo "$PWD" \
  --baseline-compiler /path/to/main/goosew \
  --candidate-compiler "$PWD/build/dev/bin/goosew" \
  --candidate-flags=--wasm-paged-stacks \
  --candidate-label "Software MMU (64 KiB pages)" \
  --widths 32,64 --engines v8,wasmtime --samples 5 \
  --output-dir bench/results/2026-12-21/wasm-paged-stacks
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-paged-stacks/results.json \
  --out-dir bench/results/2026-12-21/wasm-paged-stacks/charts --width 32 --color "#4397f5"
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-paged-stacks/results.json \
  --out-dir bench/results/2026-12-21/wasm-paged-stacks/charts --width 64 --color "#4397f5"
```
