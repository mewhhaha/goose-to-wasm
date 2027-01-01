# Snapshot 127 (`v2026.6-38`)

This release targets Goose `v2026.6`. [gosling](../../../../gosling/README.md), a compiler built from scratch, makes the Wasm.

## Changes since `v2026.6-37`

- **gosling** is part of `goosew` ([PR 141](https://github.com/mewhhaha/goose-to-wasm/pull/141)) and the default for `wasm-direct`, `aot-x64` and `aot-aarch64` ([PR 151](https://github.com/mewhhaha/goose-to-wasm/pull/151)). Pull requests 140, 142, 144, 145 and 147 to 150 made it ready for that.
- **Constants of two integer types** ([PR 143](https://github.com/mewhhaha/goose-to-wasm/pull/143)). The older compiler folded an operation on two constants by the type of the left one alone.
- [PR 146](https://github.com/mewhhaha/goose-to-wasm/pull/146) makes the checks of pull requests shorter.

## Bootstrap

Start from [Snapshot 126](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-37/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release128`. Clang came from conda-forge, with the same wrapper.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `b8ce9c3e478a85bc91b5f86e3063890354d54d343eb544f4a4f9b011f6c1f3eb`. The profile's SHA-256 is `cd841d9c0954845b8e913ead1a3dbc360ef4ba6f9dda588b5018b1371729c114`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `c5dddd8d14cc730f80743897475d56169d4915f20d255954e9c8d3918a319e89`). That program is the older compiler alone. `python3 scripts/bootstrap.py --verify --cc clang-23` adds gosling, compiled without a profile (`goosew` SHA-256 `97806c83dae370b78b62287fdff674a5f1d37604ed1cadba8062e2de5cc4c352`), and was used for everything below.

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), in random order. Medians of 5 runs. `v2026.6-37` is the published Linux build. [Data](compile-times.json)

| Program | Jobs | `v2026.6-37` | `v2026.6-38` | Faster |
|---|---:|---:|---:|---:|
| goose-surf's engine | 4 | 2,426 | 580 | 4.2 times |
| goose-surf's engine | 1 | 3,120 | 994 | 3.1 times |
| wtime | 4 | 677 | 155 | 4.4 times |
| wtime | 1 | 909 | 358 | 2.5 times |
| scriptw | 4 | 440 | 166 | 2.6 times |
| scriptw | 1 | 1,016 | 340 | 3.0 times |
| `goosew` itself | 4 | 368 | 246 | 1.5 times |
| `goosew` itself | 1 | 901 | 608 | 1.5 times |

## Qualification

`scripts/qualify.py` did not run on this release's build. It is part of GitHub's checks of the release's pull request. The sources differ from those of PR 151 only in the version.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| `test_gosling`, `test_native_units`, `test_native_c_codegen`, `test_cli_outputs`, `test_job_counts`, `test_call_shrinks`, `test_wasm_word_views`, `test_incremental_cache`, `test_wasm_sroa_multivalue`, `test_wasm_jobs`, `test_v2026_5`, `test_v2026_6`, `test_frontend_scaling` | release | 208 run, passed, 7 skipped |
| The frozen compiler of the benchmark, as Wasm and with wtime-aot, compiles its own source to the expected module | release | passed |
| All 69 test scripts | PR 151 | passed |
| WebAssembly contracts with the older compiler | PR 151 | 2,330 of 2,330 |
| WebAssembly contracts with gosling | PR 151 | as expected, with the [277 known differences](../../../../tests/conformance/gosling-gaps.json) |
| Own tests of twelve Goose projects with gosling's Wasm | PR 148 and 150 | passed, except what also fails here with the older compiler |
| GitHub's `qualify` and `hosts` | PR 151 | passed |
