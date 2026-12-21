# Upstream Goose differential testing, 2026-12-21

[Implementation checklist and reproduction](../DIFFERENTIAL_TESTING.md) · [Specification map](../SPEC_COVERAGE.md) · [Earlier corpus](../../tests/fixtures/contracts/upstream-differential/harvest/manifest.json)

## Scope and pins

Each program has eight observations. Plain Goose v2026.6, goosew native C, direct Wasm32 and direct Wasm64 each run at `-O0` and `-O2`. Rejections stop at the compiler. These are repeated observations of a program, so program counts and configuration counts are reported separately.

- Reference on Linux x86-64 with its own standard library, `goose v2026.6 (runtime 7dae532b125a)`, executable SHA-256 `cd1e768d7ebc2c3ccac7e636a88f3946912de596240028be25c4637275487ade`. The [workflow](../../.github/workflows/differential.yml) verifies the archive. The reviewed spec is at `052dc6ff`.
- Baseline goosew at `fa624aef`, SHA-256 `6538d2d1718730754798be3646117a54904b4d6d4b4647e1a9c1bcdd4033754b`. The cast fix produced `1ad705d3592480722e9e59457c4142821c33e40f568d71b9321bfdc0b4514053`. Adding the reference-field warning produced `d000b8204943972494aca9ff1e0b7be30df6f74b8bd5d0e9cd1233fbb9162d02`. All three reached a bootstrap fixed point.
- Clang 23.1.7, locked Rust Wasmtime host 50.0.1 and this repository's standard library. The threaded reference uses a native build. The Python Wasmtime host passed the 40-program pilot but lacks the thread imports.
- The [generator](../../tests/differential/generate.py) reproduced the complete 10,000-program manifest byte for byte with seed 1. Its SHA-256 is `6f49331a0167120addab436f37e6c1fbd5c47ee00cef252f4f1cf4f3b60ff865`.

## Historical baseline and findings

The 560 historical programs produced 4,480 results. All 534 execution fixtures and 26 rejection fixtures agreed on behavior across configurations. The 77 historical exclusions remain outside this run, with their reasons preserved in the manifest.

The first run produced 19 warning differences. Reduction took 567 attempts across the 19 sources. All reproduced in fresh processes. Combined source size fell from 7,996 to 6,476 bytes. The reducer groups symptoms, so the four signatures were reviewed by cause.

| Programs | Cause | Disposition |
|---:|---|---|
| 17 | Missed redundant conversions of fields, indexed values or integer expressions | Fixed the §6.3 check. Added [field and subscript cases](../../tests/fixtures/contracts/upstream-differential/contextual-widening.goose) and a [reduced varint fixture](../../tests/fixtures/contracts/upstream-differential/field-after-varint.goose). Negative literals must leave a cast that determines an operation's width intact. |
| 2 | Upstream omits the copy warning on a later read through an alias | §7.3 requires the warning. Keep [two narrowly matched decisions](../../tests/differential/decisions.json) and the [return-copy analysis](../RETURN_COPY.md). A change in the case or observation requires review. |

The baseline and cast fix were also compared on 10,878 checks and emissions using `tests/output_equivalence.py`. All exit codes, stdout and generated files matched. The 116 differences were confined to stderr on 29 sources. The new warning also exposed redundant casts in the compiler's own source. Removing them kept bootstrap warning-free.

Spot-checking these diagnostics against upstream found a separate §4.1 issue in `fixed_enums.goose`. Explicit `&` on a declared reference field should warn. An inferred local may need it. The [reference-field regression](../../tests/fixtures/contracts/upstream-differential/reference-field.goose) checks both. The pre-existing `activation_empty_effects.goose` fixture uses goosew's typed callback parameter extension. Upstream accepts static generic callbacks and rejects this spelling. The fixture measures backend behavior and is outside the live baseline.

Both regression tests failed on the preceding compiler and passed with their fixes. An initial replay stopped because the comparator treated a single runtime diagnostic as a list. A regression test now covers both expectation formats. The final compiler completed the full historical matrix in 166.09 s with six workers (3.37 programs/s). All 1,120 historical expectations still hold. The 4,480 results include 4,216 normal runs, 56 traps and 208 type rejections. Only the two reviewed copy warnings differ.

## Generated programs

| Outcome | Programs | Configurations |
|---|---:|---:|
| Normal execution | 7,000 | 56,000 |
| Deliberate bounds trap | 1,000 | 8,000 |
| Deliberate type rejection | 2,000 | 16,000 |
| Total | 10,000 | 80,000 |

Each family contributed 2,500 programs. The original run took 1,209.98 s and replay with the cast fix took 1,276.14 s, both with 14 workers on a shared machine. Both completed without disagreements or unexpected rejections. A separate comparison of all 80,000 observations across runs found identical phases, warnings, stdout, exits and trap categories.

The reference-field fix landed during replay. For that change, a separate check ran both compiler builds over all 10,000 frozen sources on the three goosew backends at both levels. All 60,000 comparisons matched on exit, stdout, stderr and emitted bytes where applicable. Execution results above come from the original run and the cast-fix replay. These programs explore variations of four bounded constructions. A clean run cannot establish correctness for all combinations.

The additional 20 programs cover seven more interactions, six pairs of equivalent programs and one [control program](../../tests/fixtures/spec/equivalence-controls.goose) with six counterexamples. All 160 configurations agreed. Each valid pair had identical observations within each configuration. Each counterexample printed two different values as expected. See the [preconditions](../../tests/differential/interactions.py) and [negative tests](../../tests/test_differential.py).

## Compiler and runtime measurements

The baseline and final compilers emitted identical C for the updated compiler sources and the [append workload](../../bench/results/2026-12-21/append-run/append.goose). Both append binaries printed `2000000 500002000000`. The test alternated order on CPU 6 after one warm-up pair. It used single-worker native standalone emission at `-O2` and Clang 23 at `-O2`.

| Median time in ms | Pairs | Baseline CPU | Final CPU | Baseline elapsed | Final elapsed |
|---|---:|---:|---:|---:|---:|
| Emit the compiler | 6 | 1,540.81 | 1,525.12 | 3,014.24 | 3,103.59 |
| Run append | 12 | 17.61 | 17.56 | 45.52 | 48.69 |

Elapsed times rose while CPU times stayed close. Other qualification jobs shared the machine. These samples cannot resolve small performance changes.

## Local qualification

The final run passed in 662.7 s with 11,783 default checks, 6,986 split-native checks, 4,797 memory64 checks, 58 native runtime steps and 357 unit tests. The last diagnostic-format regression was also run in a separate pass of all 11 harness tests and the specification map check. Bootstrap verified identical C on successive generations with eight build workers and Clang 23. The compiler emitted no bootstrap warnings.

An earlier run had two host tests fail and six skips. Building the optional hosts and making the tools available on PATH resolved those. The next run timed out on `upstream/stdlib/stdlib_byteset_blocks` at `-O0` under load. The same binary completed successfully in 23.8 s with 8.2 s of CPU time. The final run used six qualification workers and a local 60 s execution limit. The repository default remains 15 s.

## CI pilot

The first four-worker pull-request simulation took 110.62 s for 250 programs. The final compiler took 91.81 s for those 250 programs and 8.21 s for the 20 additional programs. All 2,160 results agreed. Replaying a single historical bounds failure reproduced the expected trap in all eight configurations. A temporary Wasm host that printed incorrect output caused exit 1 in the original run and replay, with the same four Wasm configurations identified. A timeout is tested separately as an incomplete matrix.

Use 250 programs on pull requests, 2,000 on main and rotating seeds for the 25,000 and 100,000 scheduled runs. Local generation verified distinct IDs and sources across four and sixteen shards of 6,250 respectively. At most four shards run at once. The slower pilot rate of 2.26 programs/s would take about 46 minutes per shard before setup. This is a local estimate. The workflow has a 120-minute job timeout. The scheduled budgets still need hosted execution. The workflow reports failures through Actions and leaves branch protection unchanged.

## Coverage experiment

The probe instrumented the generated C of the compiler with the cast fix. It compiled the selected sources to native C at `-O2` with one worker. LLVM 23.1.7 measured source branch outcomes, and edge feedback ranked candidates from the same shuffled deck. The 24-second budgets cover selection and probing. Execution counts come from joining the selected IDs to the eight-configuration matrix.

| Strategy | Sampled | Normal executions | Expected traps | Type rejections | Branches covered | Feature pairs | Retained programs |
|---|---:|---:|---:|---:|---:|---:|---:|
| Random | 506 | 2,912 | 400 | 736 | 22,694 | 36 | 22 |
| Guided | 504 | 2,896 | 416 | 720 | 22,694 | 36 | 23 |

Both strategies covered 45,882 distinct edges and 22,694 of 177,924 branch outcomes. Neither uncovered a confirmed defect, so reduction time was zero for both selections. Retain random selection by default. The limited set of templates saturates quickly. The next comparison should add interactions between nonlocal exits, partial append destinations and aliased reads. This measurement covers the native emission path and does not measure whole-language coverage.
