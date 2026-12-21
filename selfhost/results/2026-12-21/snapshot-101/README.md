# Snapshot 101 (`v2026.6-12`)

Snapshot 101 delivers a multi-wave single-core compilation speedup campaign across every compiler stage and the native C runtime (`bf3d6695..5c51f278`), reducing single-core (`--jobs 1`) Direct Wasm64 self-build instructions and wall time while keeping full Goose `v2026.6` language parity and deterministic output.

## Key changes since `v2026.6-11`

- **Frontend, parser & type checker (`046840fb`, `8797baa9`):** Faster identifier/keyword scanning, compact `Type` layout and flat type-equality fast paths, direct scope lookup tables, and leaner expression/statement checking.
- **Lifetime analysis & validation (`2191d556`, `046840fb`, `0a306b74`):** Compact holder/shrink tables, faster symbol/class-root lookups, and reduced redundant walks during lifetime preparation and final validation (plus modular holder record enforcement in `84248bf9`).
- **Optimizer (`2191d556`, `046840fb`, `8797baa9`):** Faster pass traversal, lighter IR copy/inlining bookkeeping, and scalar-only `CgHoistScan` (`84248bf9`).
- **Direct Wasm emission (`bf3d6695`, `ede147a5`, `f0c09a9a`, `0a306b74`):** Bypassed `wb_reuse_body` with inline `local.tee` peephole rewriting, dynamic temp pool allocation, leaner prescan, and faster `WbCode` / bytecode emission.
- **Native storage runtime & C backend (`ede147a5`, `02b015b7`, `a8e07e6a`, `5c51f278`):** C11-safe `memcpy` loads/stores in `native/storage.h` and `codegen_c.goose`, `uintptr_t` synthetic-bounds arithmetic, reduced runtime overhead in `native/storage_runtime.h` and `native/pools.h`, and leaner C code generation.

## Release benchmarks

Across [six GitHub Actions Ubuntu 24.04 runners](../../../../bench/results/2026-12-21/v2026.6-12/README.md) (4 vCPUs each, frozen 82,100-LOC `aeb051c4` self-build at `-O2`, Clang 23.1.8 PGO binary `cdb53b45...`), `v2026.6-12` reached:

| Build path | Xeon 6973P-C (R5) | EPYC 9V45 (R6) | EPYC 9V45 (R1) | EPYC 9V74 (R3/R4) | EPYC 7763 (R2) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 353.4 ms (**1,002×**) | 238.6 ms (**1,131×**) | 275.3 ms (**1,036×**) | 281.5–282.4 ms (**1,352–1,391×**) | 334.0 ms (**1,505×**) |
| Direct Wasm64 (`--jobs 1`) | 529.5 ms (**669×**) | 346.6 ms (**778×**) | 382.6 ms (**745×**) | 413.4–422.7 ms (**924–926×**) | 482.0 ms (**1,043×**) |
| `goosew` + wtime-aot | 1.71 s (**207×**) | 1.33 s (**203×**) | 1.41 s (**202×**) | 1.64 s (**233–239×**) | 2.05 s (**245×**) |
| `goosew` + Clang | 32.81 s (**10.8×**) | 26.60 s (**10.1×**) | 30.01 s (**9.5×**) | 36.76–38.25 s (**10.0–10.7×**) | 53.10 s (**9.5×**) |
| Upstream Goose + Clang | 354.27 s (1×) | 269.75 s (1×) | 285.08 s (1×) | 381.84–391.58 s (1×) | 502.64 s (1×) |

## Bootstrap

1. Started from the [Snapshot 100 seed](https://github.com/mewhhaha/goose-to-wasm/tree/6499635f5d75489f6f8c104415ea94d0f59c3577/bootstrap) (`c5ba92fa99d46ca1630167df4241c601ce434aec36e47a989f8e4833e989c85e`) with the `v2026.6-12` sources via `python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir build/release101/from-prev`, verifying the 3-stage C fixed point (`dceb49f2... → 7ac5c100... == 7ac5c100...`).
2. Trained a fresh atomic-counter Clang 23 PGO profile via `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --preview-build build/release101/from-prev --output build/release101/training` and installed all six frozen files into `bootstrap/` with the 3-stage proof recorded in [seed.json](../../../../bootstrap/seed.json):
   - `parent_seed_c_sha256`: `c5ba92fa99d46ca1630167df4241c601ce434aec36e47a989f8e4833e989c85e`
   - `stage1_c_sha256`: `dceb49f2d2f8a27a3b55dd74a896c774f8f4a5c2ea44643fa7ada2e8904726fd`
   - `stage2_c_sha256 == stage3_c_sha256 == c_sha256`: `7ac5c100905234d97081189fdd1eee86b16914a4f9b9981cfce1647c714b433d`
3. Rebuilt from the installed seed with `python3 scripts/bootstrap.py --verify --cc clang-23` ([bootstrap-default.json](bootstrap-default.json)), producing `goose-to-wasm v2026.6-12 (Goose v2026.6)` (`executable_sha256`: `d3f35bfe4f07d964fbf616e4528efcf82b8d679c7c887cdcc9aa56df6bf313d9`, `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`).

## Qualification

Ran `scripts/qualify.py` locally with Clang 23 against the published `v2026.6-11` Linux release baseline ([qualification.json](qualification.json)):

```sh
CC=clang-23 .venv/bin/python scripts/qualify.py --output-dir build/qual101 \
  --since v2026.6-11 --baseline /tmp/v2026.6-11/goose-to-wasm-v2026.6-11-linux-x64/bin/goosew \
  --units-pass always --jobs 8
```

| Check | Result |
| --- | --- |
| Bootstrap (`--verify`, Clang 23 PGO) | Passed in 86.0 s (`7ac5c100...` 1-stage fixed point, byte-identical `d3f35bfe...`) |
| Default contracts (`wasm-direct` + `native`) | 11,717 of 11,719 passed (0 unexpected; all 3,961 upstream rows passed) |
| Native with three program units | 6,940 of 6,940 passed (0 failed, 0 unexpected) |
| Memory64 contracts | 4,773 of 4,779 passed (0 unexpected) |
| Native runtime checks (`native/tests/check.py`) | All 54 steps passed |
| Output equivalence vs `v2026.6-11` | 10,730 cases compared, **0 exit-code differences**, 0 `-O0` Wasm diffs; expected codegen/diagnostic diffs across `native0`/`native2`/`wasm2`/`check`; total compile wall time dropped **75.382 s → 67.272 s (-10.8%)** |

The local `unit-tests` stage reproduced the 26 pre-existing stale local `goose-wasmtime` (`env.frexp`) failures with 0 new failures; the full unit-test and Rust host suites are verified cleanly on GitHub Actions CI (`ci.yml`) with a freshly built Wasmtime host. The two [Wasm32 gaps](../../../../tests/conformance/known-gaps.json) and six [memory64 gaps](../../../../tests/conformance/known-gaps-memory64.json) matched the existing lists with zero unexpected failures.
