# Faster parser, type checking, lifetime prep fusion, and Wasm emission

This batch consolidates the verified compiler speedups on top of [`3542a91`](https://github.com/mewhhaha/goose-to-wasm/commit/3542a918617ad32d3512283622287ecc8e526488) while preserving byte-for-byte identical outputs across all checked targets.

## What changed

- **Frontend and optimizer (`lexer.goose`, `parser.goose`, `checker.goose`, `optimizer.goose`):**
  - Trim repeated work in identifier lexing, expression/statement parsing, local/member lookup, and optimization passes without changing generated code or diagnostics.
- **Lifetime checker (`checker_lifetimes.goose`):**
  - Consolidate call-signature, shrink-flow, and zero-epoch structural cleanups (`life_used_after_cached`, MRU `symbol_last_cell`, `first_holder` loop walks, `NF_MAY_SHRINK` hold elision, `LifeSet.flags` guards, lazy `future_hash`, and no-churn effect merge).
  - Fuse lifetime body preparation into a single pass (`LifeBodyCol`) using grow-only cursors and plain upstream Goose v2026.6-clean borrowing.
- **Wasm writer and emission (`wasm.goose`, `codegen.goose`, `selfhost/wasm-jobs/finalize.goose`, `selfhost/wasm-jobs/check.py`):**
  - Switch hot `WbCode` writes to a value-style buffered writer (`WbCode` by value inside `CgBody`) and tighten body compaction/peephole passes.
  - Extend `tests/test_cli_outputs.py` and `tests/test_wasm_peephole.py` for regression coverage.

## Deterministic instruction comparison on frozen self-compile

Each compiler rebuilt the same frozen selfhost snapshot (`0eed9a5485db7a77426656537a6be75a01aea4b2`) at `-O2 --wasm-memory64 --wasm-max-pages 4194304` to the exact same 9,892,635-byte module (`1f45aab3362310512cc628721e4c14bee0eb7e39e53bbdac0902d2302abe3115`).

> Note: The host experienced sustained external load (`other_cpus` 15.4–15.8 on 16 logical CPUs) during measurement, so low-contention paired wall-clock timings were not recorded here and the top-level README charts remain pinned to `3542a91`. All instruction counts below are deterministic (`inst16` retired guest instructions and Linux `perf_event_open` user-mode retired instructions).

### Portable Wasm compiler per-phase guest instructions (`inst16`, `--jobs 3`)

| Phase (millions of retired guest instructions) | `3542a91` (`scans`) | `prep-fusion` | Delta |
| --- | ---: | ---: | ---: |
| Parse | 728.6 | 573.7 | -21.3% |
| Type checking (excl. lifetimes) | 1,711.4 | 1,367.7 | -20.1% |
| Lifetime checking | 3,623.2 | 2,503.0 | -30.9% |
| Worker handoff (`send`) | 5.2 | 5.4 | +3.9% |
| **Main critical path (`parse + type + lifetime + send`)** | **6,068.4** | **4,449.8** | **-26.7%** |
| Worker optimization | 1,557.3 | 1,204.8 | -22.6% |
| Worker Wasm emission | 2,657.2 | 2,470.6 | -7.0% |

Source: [`stages.json`](stages.json).

### Whole-process retired user instructions (`perf_event_open`)

| Configuration | Jobs | `3542a91` | `prep-fusion` | Delta | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native `-O2` `goosew` | 1 | 5.756 B | 4.955 B | -13.9% | 390.7 → 382.4 |
| Native `-O2` `goosew` | 8 | 7.297 B | 6.629 B | -9.2% | 575.9 → 577.7 |
| Portable Wasm (`aquick20` FastCompile) | 3 | 20.283 B | 17.738 B | -12.5% | 919.0 → 922.4 |
| Portable Wasm (`d26-w104`) | 3 | 18.342 B | 15.834 B | -13.7% | 939.2 → 933.2 |

Source: [`instructions.json`](instructions.json), pinned tools in [`tools.json`](tools.json).

## Qualification and equivalence

Full evidence is recorded in [`qualification.json`](qualification.json), [`checks.json`](checks.json), [`packet-checks.json`](packet-checks.json), [`runtime.json`](runtime.json), and [`startup.json`](startup.json):

- **3-stage bootstrap fixed point (`scripts/bootstrap.py --verify`):** `fixed_point: true` (`gen2 == gen3` C SHA-256 `c3c6e13d3811cd3b...`).
- **Plain upstream Goose v2026.6 check:** `goose check selfhost/main.goose --stdlib stdlib` exited `0`.
- **Conformance:**
  - Native + Wasm32 (`--timeout 60 --jobs 3`): `11,717 / 11,719` passed (`2` known gaps, `0` unexpected; initial 15s-timeout run at loadavg 110 timed out only on `-O0` `upstream/stdlib/stdlib_byteset_blocks`, which also passed `2/2` standalone).
  - Native split units (`--native-units 3`): `6,940 / 6,940` passed (`0` failures).
  - Direct Wasm64: `4,773 / 4,779` passed (`6` known gaps, `0` unexpected).
  - Outlined Wasm64 / Wasm32 (`--wasm-outline`): `4,773 / 4,779` and `4,777 / 4,779` passed (`0` unexpected), serial and parallel compiler outputs match byte-for-byte.
- **Native runtime checks (`native/tests/check.py`):** `54 steps ok`.
- **Output equivalence:** `10,721 / 10,721` (`0` differing) in qualification plus `20,075 / 20,075` (`0` differing) wide equivalence; `9 / 9` runtime benchmarks (`runtime.json`) emit byte-identical Wasm modules.
- **Unit & focused suites:** `253` qualification unit tests `OK` (`3` skipped), `14 / 14` `test_wasm_threads` + `test_wasm_peephole` `OK`, `10 / 10` watch + SROA (`--wasm-outline --wasm-bundled-host --wasm-worker-arrays`) `OK`, and both worker-array (`checks.json`) and packet (`packet-checks.json`) AOT + V8 self-checks passed.
