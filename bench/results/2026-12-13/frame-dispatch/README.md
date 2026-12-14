# Lazy activation frames, SROA alias forwarding, and `br_table` dispatch in Direct Wasm

This batch adds Direct Wasm codegen improvements to `selfhost/codegen.goose` (with a 2-line context refresh in `selfhost/wasm-jobs/pipeline.patch`) on top of [`233c2a2`](https://github.com/mewhhaha/goose-to-wasm/commit/233c2a2a3f9d6110401fa7f0dea315637e46da3c).

## What changed

- **Dead `heap_mark` elimination & on-demand frame addressing:** Prescan fixpoint tracks which functions actually require a heap mark (`global 1`) and folds direct frame offsets instead of materializing frame addresses upfront.
- **Deferred/lazy activation frames & region marks (`--wasm-outline`):** Functions with fast early exits defer frame allocation to a shared `frame_alloc` helper (or splice the prelude inline at top-level dominance) with direct `0x0f` returns, while keeping watch-mode hot-splice builds SHA-256 bit-exact via `CG_ENC_LINE` fixups on lazy `frame_alloc` calls.
- **Staged in-place `N_RECORD` lowering, SROA `const T&` alias forwarding, & non-loop call-spill:** Avoids redundant frame spills for small structs passed by `const T&` and lowers direct record constructions in place.
- **Control-flow & integer-dispatch lowering:** Bitmask range checks for dense equality chains, guarded `br_table` dispatch for multi-arm `if`/`else if` and early-exit sequences, and narrow constant normalization.
- **Prescan type-query memoization:** Single packed `u16[:]` `CgPrescan.type_cache` memoizing `cg_type_heap_flags`, `cg_type_borrows`, and `cg_sroa_struct` per prescan pass to keep self-emission overhead low.

## Building from the same source with upstream Goose

Using the pinned `aeb051c` compiler sources and matching background CPU use against the pinned upstream Goose v2026.6 + Clang run (`260.51 s`, [`front.json`](front.json)):

| Build path | Median (5 runs) | Range | Speedup vs upstream | Output verification |
| --- | ---: | ---: | ---: | --- |
| Direct Wasm64 | **0.393 s** | 0.389–0.406 s | **664×** | Rebuilds exact 9,892,635 B Wasm64 compiler |
| Native Linux x64 via `wtime-aot` v0.14.0 | **0.838 s** | 0.812–0.858 s | **311×** | Rebuilds exact 9,892,635 B Wasm64 compiler |
| Upstream Goose v2026.6 + Clang (`-O2`) | 260.51 s | — | 1× | Reference (`aeb051c`) |

## Reference runs

Eight fresh low-contention runs per configuration rebuilding the full frozen source tree at `-O2 --wasm-memory64 --wasm-max-pages 4194304` to the exact 9,810,934-byte Wasm64 module (`7b6e9c100c0cf634...`, [`controls.json`](controls.json)):

| Compiler or engine | Jobs | Median, s | Range, s | User insns, B | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native `goosew` | 1 | 0.560 | 0.522–0.596 | 5.07 | 383 | 3.31 |
| Native `goosew` | 8 | 0.455 | 0.420–0.473 | 6.76 | 588 | 3.59 |
| V8 (cold) | 3 | 0.898 | 0.852–1.015 | 19.47 | 1,079 | 2.98 |
| Regular `wtime-aot` (cold) | 3 | 0.719 | 0.700–0.805 | 22.26 | 1,050 | 2.55 |
| FastCompile (cold) | 2 | 0.653 | 0.640–0.758 | 17.35 | 916 | 2.37 |
| FastCompile (cold) | 3 | 0.628 | 0.603–0.673 | 17.38 | 919 | 3.05 |
| Prepared `wtime-aot` (cached) | 3 | 0.509 | 0.500–0.529 | 8.37 | 788 | 3.20 |

On the same portable compiler, FastCompile used **41% fewer instructions** than regular `wtime-aot` at startup with `--help` (`8.26 B` vs `13.91 B`, [`startup.json`](startup.json)) and **22% fewer** for a full three-job rebuild (`17.38 B` vs `22.26 B`).

## Deterministic instruction comparison on frozen self-compile

Each compiler rebuilt the same frozen selfhost snapshot (`0eed9a5485db7a77426656537a6be75a01aea4b2`) at `-O2 --wasm-memory64 --wasm-max-pages 4194304`. This batch reduces the generated frozen selfhost Wasm64 module from **9,892,635 B** to **9,810,934 B** (**-81,701 B**, SHA-256 `7b6e9c100c0cf634...`).

> Note: The deterministic per-phase (`inst16`) and initial `instructions.json` rows below were captured before the low-contention window; the quiet wall-clock runs are in [`front.json`](front.json) and [`controls.json`](controls.json) above.

### Portable Wasm compiler per-phase guest instructions (`inst16`, `--jobs 3`)

| Phase (millions of retired guest instructions) | `3542a91` (`scans`) | `233c2a2` (`prep-fusion`) | `frame-dispatch` | vs `233c2a2` | vs `3542a91` |
| --- | ---: | ---: | ---: | ---: | ---: |
| Parse | 728.6 | 573.7 | 550.7 | -4.0% | -24.4% |
| Type checking (excl. lifetimes) | 1,711.4 | 1,367.7 | 1,285.1 | -6.0% | -24.9% |
| Lifetime checking | 3,623.2 | 2,503.0 | 2,356.1 | -5.9% | -35.0% |
| Worker handoff (`send`) | 5.2 | 5.4 | 5.2 | -3.7% | 0.0% |
| **Main critical path (`parse + type + lifetime + send`)** | **6,068.4** | **4,449.8** | **4,197.2** | **-5.7%** | **-30.8%** |
| Worker optimization | 1,557.3 | 1,204.8 | 1,129.4 | -6.3% | -27.5% |
| Worker Wasm emission | 2,657.2 | 2,470.6 | 2,578.4 | +4.4% | -3.0% |

Source: [`stages.json`](stages.json). Note that on `--jobs 3`, the worker (`opt + emit = 3,707.8 M`) still finishes 489.4 M instructions ahead of the main critical path (`4,197.2 M`).

### Whole-process retired user instructions (`perf_event_open`)

| Configuration | Jobs | `3542a91` | `233c2a2` | `frame-dispatch` | vs `233c2a2` | vs `3542a91` | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Portable Wasm (`aquick20` FastCompile) | 3 | 20.283 B | 17.738 B | **17.377 B** | **-2.0%** | **-14.3%** | 928.8 |
| Portable Wasm (`d26-w104`) | 3 | 18.342 B | 15.834 B | **15.620 B** | **-1.4%** | **-14.8%** | 933.9 |
| Native `-O2` `goosew` | 1 | 5.756 B | 4.955 B | 5.068 B | +2.3% | -12.0% | 382.3 |
| Native `-O2` `goosew` | 8 | 7.297 B | 6.629 B | 6.757 B | +1.9% | -7.4% | 591.0 |

Source: [`instructions.json`](instructions.json), pinned tools in [`tools.json`](tools.json). Native `-O2` adds ~2% compilation work for the richer Direct Wasm lowering passes while cutting portable Wasm compiler instructions and generated Wasm execution cost.

## Generated program runtime (`dr20` pre-cached AOT, `-O2 --wasm-memory64 --wasm-outline`)

All 10 standalone Goose benchmarks matched pinned expected output SHA-256 digests (`runtime-instructions.json`):

| Benchmark | `233c2a2` insns | `frame-dispatch` insns | Delta | Wasm bytes |
| --- | ---: | ---: | ---: | ---: |
| `sudoku` | 49.72 M | 47.56 M | **-4.33%** | 19,725 → 19,409 |
| `sorting` | 1,812.39 M | 1,812.36 M | -0.00% | 71,118 → 69,754 |
| `push` | 141.98 M | 142.01 M | +0.02% | 1,254 → 1,334 |
| `bytes` | 150.25 M | 150.26 M | +0.01% | 1,702 → 1,778 |
| `life` | 39.59 M | 39.71 M | +0.30% | 22,972 → 23,054 |
| `sieve` | 5.42 M | 5.43 M | +0.25% | 16,719 → 16,842 |
| `squares` | 0.99 M | 0.99 M | +0.60% | 923 → 1,021 |
| `vm` | 1.29 M | 1.30 M | +0.89% | 23,775 → 23,947 |
| `tour` | 1.38 M | 1.39 M | +0.72% | 23,448 → 23,683 |
| `maze` | 1.58 M | 1.61 M | +1.86% | 30,929 → 30,812 |

## Qualification

Full evidence is recorded in [`qualification.json`](qualification.json), [`checks.json`](checks.json), [`packet-checks.json`](packet-checks.json), [`startup.json`](startup.json), and [`runtime-instructions.json`](runtime-instructions.json):

- **3-stage bootstrap fixed point (`scripts/bootstrap.py --verify`):** `fixed_point: true` (`gen2 == gen3` C SHA-256 `f44e601777c57d31...`).
- **Plain upstream Goose v2026.6 check:** `goose check selfhost/main.goose --stdlib stdlib` exited `0` (`0` errors).
- **Conformance (`--timeout 60`):**
  - Native + Wasm32 (`--jobs 3`): `11,717 / 11,719` passed (`2` known gaps, `0` unexpected).
  - Native split units (`--native-units 3`): `6,940 / 6,940` passed (`0` failures).
  - Direct Wasm64: `4,773 / 4,779` passed (`6` known gaps, `0` unexpected).
  - Outlined Wasm64 / Wasm32 (`--wasm-outline`): `4,773 / 4,779` and `4,777 / 4,779` passed (`0` unexpected); serial (`--jobs 1`) and parallel (`--jobs 6`) compiler outputs match byte-for-byte.
- **Native runtime checks (`native/tests/check.py`):** `54 steps ok`.
- **Unit & focused suites:** `253` qualification unit tests `OK` (`3` skipped), `14 / 14` `test_wasm_threads` + `test_wasm_peephole` `OK`, `10 / 10` watch + SROA (`--wasm-outline --wasm-bundled-host --wasm-worker-arrays`) `OK` (including watch hot-splice bit-exactness), `104 / 104` `cases353` V8 + `--jobs 1 == --jobs 3` exact, and both worker-array (`checks.json`) and packet (`packet-checks.json`) AOT + V8 self-checks passed (`16 / 16` each).
