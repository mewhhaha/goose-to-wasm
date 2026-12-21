# Software MMU (`--wasm-paged-stacks`) — Experimental Benchmark Report (Hardened Round 2)

**Date:** 2026-12-21  
**Branch:** `experiment/wasm-paged-stacks` (based on `main` `2dae2135dff11920b69ec86ad971967a9bc26a50`)  
**Flag:** `--wasm-paged-stacks` (opt-in; default flag-off Wasm32 & Wasm64 output is 100% SHA-256 byte-identical to `main`)

## Architecture Summary (Hardened Round 2)

`--wasm-paged-stacks` replaces fixed physical region partitions with a module-internal **Software MMU** over `memory 0` backed by a shared pool of **4 KiB software pages** (sub-paged 16 per 64 KiB Wasm page) accelerated by a **loop-inline 2-slot Read/Write Software TLB**:

- **Zero host runner changes:** Standard exported `memory 0` and existing `goose.*` / `env.*` imports work unchanged across Node (V8) and Wasmtime (`goose-wasmtime`). Host I/O (`goose.write`, `goose.abort`, `os::write_stdout`, `os::read_file`, etc.) is wrapped inside the emitted module, with multi-reserve staging flush support in `goose.reserve`.
- **4 KiB sub-paging & adaptive 2-level radix page table:**
  - Opening a stack commits **0** physical pages; a 1-page stack (`<= 4 KiB`) stores its physical page number inline in descriptor word 5 (`0` page-table pages).
  - Stacks of `2..1,024` pages (`<= 4 MiB`) lazily allocate one flat 4 KiB page table (`1,024 × u32` entries -> single-indirection lookup).
  - Stacks exceeding `4 MiB` (`1,025..1,048,575` pages, up to **`4 GiB - 4 KiB` virtual per stack** in Wasm64) seamlessly promote the flat table into `L2[0]` of a 2-level 4 KiB radix (`L1[1024] -> L2[1024]`, tagged by `pt_phys_addr = l1 | 1`) with zero entry copying and only 4 KiB overhead per 4 MiB touched.
  - Physical allocation pops from the O(1) intrusive free-page stack (`global 5`) before bumping `global 6` in 4 KiB steps, calling `memory.grow` in 64 KiB Wasm pages only on Wasm-page boundaries. Under micro-budgets (`--wasm-max-pages 2` = 128 KiB), this yields 26+ concurrent 4 KiB pages — bringing conformance to **4,797 / 4,797 (100.0%)** on both Wasm32 and Wasm64.
- **Loop-inline 2-slot Read/Write Software TLB (`globals 12..19`):**
  - Caches two Read translations (`$tlb_r0`, `$tlb_r1`) and two Write translations (`$tlb_w0`, `$tlb_w1`) as `(page_tag, delta)` pairs (`phys = va + delta`), uniformly caching both virtual (`va < 0`) and identity-mapped physical (`va >= 0`, `delta = 0`) pages.
  - A single unsigned range test `(va - tag) <=u (4096 - width)` verifies **both** TLB hit **and** non-straddling within the 4 KiB page in one branch, dispatching directly to native `memory 0` load/store opcodes (including `v128` slices in Wasm64 and `same_bytes` equality loops).
  - Inlined in loops (`loop_depth > 0`) at `-O2` while non-loop and `-O0` sites emit compact 3-byte helper calls (which still check the TLB before walking the page table), keeping the 82k-LOC `selfhost/main.goose` module at **13.38 MiB** (+27% vs baseline) instead of 17.6+ MiB.
  - Any page release in `MMU_SHRINK_DESC` (`cg_restore_regions`, `MMU_OPEN` reuse, `os::trim_memory()`) resets all TLB tags/deltas to `(0, 0)` (which safely maps only static physical page 0 `[0, 4095]` with `delta = 0`).

## Round 1 vs Hardened Round 2 Summary

![Round 1 vs Hardened Round 2 Delta](charts/hardening_delta.svg)

| Metric | Round 1 (64 KiB, no TLB) | Hardened Round 2 (4 KiB + TLB) | Improvement |
| --- | --- | --- | --- |
| `wasm-direct` conformance (Wasm32, `-O0`/`-O2`) | 4,775 / 4,797 (99.54%) | **4,797 / 4,797 (100.0%)** | All 22 `max_pages=2` fixed |
| `wasm-direct` conformance (Wasm64, `-O0`/`-O2`) | 4,775 / 4,797 (99.54%) | **4,797 / 4,797 (100.0%)** | All 22 `max_pages=2` fixed |
| `sorting` overhead vs baseline (Wasm32, V8) | 3.36× | **0.89×** | **3.76× faster** (vs baseline) |
| `sorting` overhead vs baseline (Wasm64, V8) | 3.05× | **0.84×** | **3.64× faster** (vs baseline) |
| `sorting` overhead vs baseline (Wasm32, Wasmtime) | 9.55× | **2.45×** | **3.90× faster** (vs baseline) |
| `sorting` overhead vs baseline (Wasm64, Wasmtime) | 10.87× | **2.02×** | **5.37× faster** (vs baseline) |
| `sort_throughput` overhead (Wasm32/64, Wasmtime) | 2.86× / 2.53× | **1.97× / 1.99×** | **1.27–1.45× faster** |
| Grown memory (`asymmetric_skew` / `scope_churn`) | 11.50 / 1.88 MiB | **10.38 / 1.56 MiB** | **-9.7% / -17.0% tighter** |
| Tier-2 82k-LOC `selfhost/main.goose` (0 profile) | Untested | **4/4 PASS** (V8 & Wasmtime) | Bit-exact `squares`, 2.9–3.5 s full check |

## Methodology & Pinned Environment

- **Host:** `Linux-7.3.9-1-cachyos-x86_64-with-glibc2.44` (x86_64, 16 CPUs)
- **Engines:**
  - **V8:** Node `v26.7.0` via `scripts/run_wasm.mjs --timing-json`
  - **Wasmtime:** `host/rust/target/release/goose-wasmtime --no-cache --timing-json` (Wasmtime 50)
- **Compilers:**
  - **Baseline:** `main` (`2dae2135dff11920b69ec86ad971967a9bc26a50`) built via `scripts/bootstrap.py`
  - **Candidate:** `experiment/wasm-paged-stacks` (Hardened Round 2) built via `scripts/bootstrap.py --build-dir build/dev --jobs 8`, invoked with `-O2 --wasm-paged-stacks`
- **Arms & Sampling:** 5 interleaved paired samples per `(workload, width, engine)`, reporting median `_start()` execution time (`start_ms_median`), total grown linear memory measured via V8 `memory.buffer.byteLength`, and emitted `.wasm` size:
  - **Baseline (16 MiB budget):** `--wasm-max-pages 256`
  - **Baseline (256 MiB roomy reference):** `--wasm-max-pages 4096`
  - **Candidate (16 MiB budget):** `--wasm-max-pages 256 --wasm-paged-stacks`

### Default Flag-Off Byte Identity

Compiling without `--wasm-paged-stacks` produces 100% SHA-256 byte-identical `.wasm` modules against `main`:

| Example | Width | SHA-256 (Baseline == Candidate) |
| --- | --- | --- |
| `examples/sorting.goose` | Wasm32 | `9a5b738108587309998e4d5f9f20fbcad31ae1163ad8aae04cee4e508a367709` |
| `examples/sorting.goose` | Wasm64 | `0de390437fc1c07a8dbdcd79d48a00cfc862797ce0c27a54324f37dd2f899e4c` |
| `examples/sieve.goose` | Wasm32 | `05eff5456c45c583fd728df754a28acb7dcf981bb1dfda76dd029a58176210af` |
| `examples/sieve.goose` | Wasm64 | `0ed044e56379362eab396cd21ca8826498de685ade6143aeabeda149b390404c` |

## Tier-1 Micro & Kernel Benchmark Results

### Wasm32

| Workload | V8 Base 16 MiB | V8 Cand 16 MiB | V8 Roomy 256 MiB | Wasmtime Base 16 MiB | Wasmtime Cand 16 MiB | Wasmtime Roomy 256 MiB | Grown MiB (B16 / R256 / C16) | Module Size B / C (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | **TRAP** | 27.85 ms | 17.12 ms | **TRAP** | 10.23 ms | 5.69 ms | TRAP / 256.00 / **9.81** | 15,912 / 19,980 |
| `asymmetric_skew` | **TRAP** | 15.39 ms | 8.87 ms | **TRAP** | 8.76 ms | 6.45 ms | TRAP / 256.00 / **10.38** | 9,293 / 12,264 |
| `lockstep_growth` | 12.43 ms | 22.29 ms | 9.26 ms | 5.93 ms | 22.58 ms | 5.96 ms | 16.00 / 256.00 / **8.31** | 2,986 / 6,973 |
| `sort_throughput` | 57.90 ms | 90.78 ms | 45.81 ms | 77.29 ms | 152.54 ms | 53.05 ms | 16.00 / 256.00 / **4.12** | 15,435 / 20,354 |
| `scope_churn` | 214.59 ms | 2.16 ms | 211.18 ms | 74.80 ms | 1.67 ms | 52.45 ms | 16.00 / 256.00 / **1.56** | 14,368 / 18,349 |
| `sorting` | 458.24 ms | 409.81 ms | 466.54 ms | 141.50 ms | 346.81 ms | 129.91 ms | 12.81 / 204.81 / **1.00** | 74,570 / 90,441 |
| `sieve` | 5.07 ms | 3.44 ms | 4.28 ms | 1.08 ms | 1.16 ms | 1.18 ms | 16.00 / 256.00 / **1.00** | 17,758 / 21,945 |

![Wasm32 V8 Runtime](charts/runtime_v8_w32.svg)
![Wasm32 Wasmtime Runtime](charts/runtime_wasmtime_w32.svg)
![Wasm32 Grown Linear Memory](charts/memory_w32.svg)
![Wasm32 Module Size](charts/module_size_w32.svg)

### Wasm64 (`--wasm-memory64`)

| Workload | V8 Base 16 MiB | V8 Cand 16 MiB | V8 Roomy 256 MiB | Wasmtime Base 16 MiB | Wasmtime Cand 16 MiB | Wasmtime Roomy 256 MiB | Grown MiB (B16 / R256 / C16) | Module Size B / C (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `live_aliases` | **TRAP** | 25.39 ms | 15.58 ms | **TRAP** | 24.94 ms | 12.23 ms | TRAP / 256.00 / **9.81** | 15,981 / 20,592 |
| `asymmetric_skew` | **TRAP** | 15.40 ms | 13.17 ms | **TRAP** | 9.95 ms | 7.33 ms | TRAP / 256.00 / **10.38** | 9,354 / 12,771 |
| `lockstep_growth` | 29.87 ms | 54.99 ms | 21.64 ms | 18.55 ms | 37.43 ms | 10.90 ms | 16.00 / 256.00 / **8.31** | 3,012 / 7,541 |
| `sort_throughput` | 50.85 ms | 108.82 ms | 48.51 ms | 48.63 ms | 96.66 ms | 61.52 ms | 16.00 / 256.00 / **4.12** | 15,514 / 20,987 |
| `scope_churn` | 204.45 ms | 2.32 ms | 201.76 ms | 118.76 ms | 1.55 ms | 104.59 ms | 16.00 / 256.00 / **1.56** | 14,480 / 19,024 |
| `sorting` | 563.04 ms | 471.55 ms | 498.09 ms | 237.65 ms | 480.81 ms | 221.51 ms | 12.81 / 204.81 / **1.00** | 76,871 / 93,220 |
| `sieve` | 4.17 ms | 5.10 ms | 3.31 ms | 1.60 ms | 1.20 ms | 1.29 ms | 16.00 / 256.00 / **1.00** | 18,090 / 22,822 |

![Wasm64 V8 Runtime](charts/runtime_v8_w64.svg)
![Wasm64 Wasmtime Runtime](charts/runtime_wasmtime_w64.svg)
![Wasm64 Grown Linear Memory](charts/memory_w64.svg)
![Wasm64 Module Size](charts/module_size_w64.svg)

> **Note on `scope_churn` runtime:** Beyond O(1) 4 KiB page recycling (keeping grown memory at **1.56 MiB** across 40 × 1 MiB allocations), `--wasm-paged-stacks` enables the bulk `MMU_FILL` path on `resize()` even for small modules where baseline's `p.wasm_outline` threshold is off, replacing 40M scalar byte stores with native 4 KiB `memory.fill` chunks.

## Tier-2 Real-World Self-Hosting Evaluation (`selfhost/main.goose`, 82k LOC)

Compiled `selfhost/main.goose` with `-O2 --wasm-memory64 --wasm-max-pages 262144 --wasm-paged-stacks` and **zero `--wasm-region-profile`** (recorded in `selfhost_eval.json`):

- **Compiler build:** `ok = true`, `422.19 ms`, **`14,027,489` bytes (13.38 MiB)** vs ~11.0 MiB baseline (+27%)
- **Native `examples/squares.goose -O2` reference SHA-256:** `efb33fde3b943dfe2e9c6be1d93ce1f95dfcbcb8273b724cdecfaa68cef097a8`

| Engine | Task | Result | SHA-256 Match | `_start` Time | Compile + Instantiate | Wall Time | Peak RSS |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| **V8 (Node 26, 16 GiB cap)** | `compile_squares` | **PASS** | **Exact** | **203.62 ms** | 25.13 ms | 333.60 ms | **193.29 MiB** |
| **V8 (Node 26, 16 GiB cap)** | `check_selfhost` (82k LOC) | **PASS** | N/A | **3,536.31 ms** | 30.10 ms | 3,712.32 ms | **477.66 MiB** |
| **Wasmtime 50 (`--no-cache`)** | `compile_squares` | **PASS** | **Exact** | **1.25 ms** | 4,385.80 ms | 4,496.16 ms | 1,510.35 MiB |
| **Wasmtime 50 (`--no-cache`)** | `check_selfhost` (82k LOC) | **PASS** | N/A | **2,931.81 ms** | 4,637.32 ms | 7,691.91 ms | 1,494.98 MiB |

## Verification Summary

- **Unit tests (`tests/test_wasm_paged_stacks.py`):** **10/10 passed** on both Wasm32 and Wasm64, both V8 and Wasmtime (default-off SHA-256 identity, `live_aliases`, `asymmetric_skew`, `lockstep_growth`, `scope_churn` + `trim_memory`, cross-page odd-struct straddle + overlapping copy, memory exhaustion trap + Wasm32 2 GiB cap, >4 KiB host I/O, **4 KiB sub-paging under `--wasm-max-pages 2`**, and **TLB invalidation across scope reuse + 2-level radix shrink/regrow**).
- **Full conformance (`tests/conformance.py --targets wasm-direct` at `-O0` & `-O2`):**
  - **Wasm32:** **`4,797 / 4,797` (100.0%, 0 failures)** — all 22 Round 1 `maximum_pages=2` failures resolved.
  - **Wasm64:** **`4,797 / 4,797` (100.0%, 0 failures)** — all 22 Round 1 `maximum_pages=2` failures resolved.

## Pros & Cons

### Pros
1. **100.0% conformance (`4,797 / 4,797` Wasm32 & Wasm64) + real 82k-LOC self-hosting with zero region profile:** 4 KiB sub-paging eliminates every `maximum_pages = 2` micro-budget failure, and the full 82k-LOC `goosew` compiler runs unmodified on both V8 (478 MiB peak RSS, 3.54 s full self-check) and Wasmtime (2.93 s full self-check) with bit-exact `.wasm` output.
2. **Eliminates fixed-partition fragmentation with ultra-tight physical footprint:** `live_aliases` (**9.81 MiB**) and `asymmetric_skew` (**10.38 MiB**) pass comfortably under a 16 MiB cap where baseline fixed regions trap, using **24–26× less grown linear memory** than the 256 MiB roomy baseline; `scope_churn` drops to **1.56 MiB**, `sort_throughput` to **4.12 MiB**, and `sorting`/`sieve` to **1.00 MiB**.
3. **Loop-inline 2-slot Read/Write TLB crushes hot-loop slowdown:** `sorting` improves **3.6–3.8× on V8** (reaching **0.84–0.89×** of baseline!) and **3.9–5.4× on Wasmtime** (dropping from **9.55–10.87×** down to **2.02–2.45×**); `sort_throughput` drops to **1.57–2.14×** across both engines and widths.
4. **Zero host ABI / runner modifications & universal engine support:** Runs on unmodified V8 (Node) and Wasmtime (`goose-wasmtime`) over standard single `memory 0`, preserving pointer/slice stability across growth up to `4 GiB - 4 KiB` per stack (Wasm64) without relocation or forwarding tables.
5. **Controlled module-size growth:** Inlining TLB checks only in loops (`loop_depth > 0`) at `-O2` keeps `sorting` at +21% (+16 KiB) and the 82k-LOC `selfhost/main.goose` compiler at **13.38 MiB** (+27% vs ~11 MiB baseline, down 4.4 MiB from naive everywhere-inlining).

### Cons
1. **Remaining ~2× software-translation overhead on Wasmtime hot loops and 4-stream round-robin thrashing:** While `sorting` on V8 now matches/beats baseline (`0.84–0.89×`), Wasmtime still pays `~2.0–2.5×` on `sorting` and `~2.0×` on `sort_throughput`. Workloads that alternate strictly across `>= 4` simultaneous read/write streams on every iteration (`lockstep_growth`) exceed the 2-slot Read / 2-slot Write TLB capacity and fall back to page-table walks (`~1.8–3.8×`).
2. **Wasmtime cold JIT compile cost on huge modules:** Even with loop-selective TLB inlining, the +27% code expansion on `selfhost/main.goose` (13.38 MiB) raises Wasmtime `--no-cache` cold compile time (~4.4–4.6 s) and compiler RSS (~1.5 GiB), whereas V8's Liftoff tier compiles and instantiates in **25–30 ms** with **193–478 MiB** peak RSS.
3. **Host extern staging copy for cross-page slices:** Host calls taking multi-page slices (`os::read_file`, `os::write_file`) stage contiguous buffers on the activation stack (requiring an appropriately sized activation arena for multi-MiB I/O, currently 16 MiB for `max_pages > 4096`).
4. **Wasm32 virtual address-space cap:** Sign-bit tagging still caps Wasm32 physical memory at `--wasm-max-pages <= 32768` (2 GiB) and divides the upper 2 GiB virtual space by `R` (now supporting `shift` down to `12`, i.e., up to 524,288 regions). Wasm64 has no such practical constraint (`4 GiB - 4 KiB` per stack across `2^31` stacks).

## Reproduction

```sh
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8
GOOSE_COMPILER=$PWD/build/dev/bin/goosew python3 -m unittest -v tests/test_wasm_paged_stacks.py
python3 "$KIT/run_suite.py" --repo "$PWD" \
  --baseline-compiler /path/to/main/goosew \
  --candidate-compiler "$PWD/build/dev/bin/goosew" \
  --candidate-flags=--wasm-paged-stacks \
  --candidate-label "Software MMU (4 KiB + TLB)" \
  --widths 32,64 --engines v8,wasmtime --samples 5 \
  --output-dir bench/results/2026-12-21/wasm-paged-stacks
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-paged-stacks/results.json \
  --out-dir bench/results/2026-12-21/wasm-paged-stacks/charts --width 32 --color "#4397f5"
python3 "$KIT/make_charts.py" bench/results/2026-12-21/wasm-paged-stacks/results.json \
  --out-dir bench/results/2026-12-21/wasm-paged-stacks/charts --width 64 --color "#4397f5"
python3 "$KIT/selfhost_eval.py" --repo "$PWD" \
  --compiler "$PWD/build/dev/bin/goosew" \
  --flags=--wasm-paged-stacks \
  --label "Software MMU (4 KiB + TLB)" \
  --engines v8,wasmtime \
  --output bench/results/2026-12-21/wasm-paged-stacks/selfhost_eval.json
```
