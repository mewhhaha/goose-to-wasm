# Snapshot 128 (`v2026.6-39`)

This release targets Goose `v2026.6`. It fixes wrong results of `v2026.6-38`, and [gosling](../../../../gosling/README.md) makes C and native programs too.

## Changes since `v2026.6-38`

- **Wrong results** ([PR 153](https://github.com/mewhhaha/goose-to-wasm/pull/153)): `==` on structs and enums that hold slices, blocks whose parameter is a reference, `main` with a result, and indexes of an array (`u32 in xs`) sent between threads.
- **C and native programs** ([PR 154](https://github.com/mewhhaha/goose-to-wasm/pull/154)) come from gosling. In Wasm this also fixes `--library` programs with a `main`, which did not run it.
- **Memory limits**: `--wasm-memory64 --wasm-max-pages 65536` gives `wasm-direct` modules at most 262,144 pages (16 GiB), also where `v2026.6-38` went over it. A full array names the limit.
- **Imports**: each `extern` function is an import of its own, so that two can have one name.

## Bootstrap

Start from [Snapshot 127](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-38/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release129`. Clang came from conda-forge, with the same wrapper.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `0259cb6074eca73f01c7b74cbd0c5dccf87c468920be1b27b7c2eb821f95f8b4`. The profile's SHA-256 is `f8872838f25fd1a1c998c9598eacfdf265b9c19ec68426609feecb036f4e7fc0`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `d38ff9d49dbb5205514da4acf96754cf0a2da7342c2e24e235de8d3b41019c82`). That program is the older compiler alone. `python3 scripts/bootstrap.py --verify --cc clang-23` adds gosling, compiled without a profile (`goosew` SHA-256 `a329d1c020458af7623817317511d7d9e6d4fb866a5f418f7143389c8110dbb8`), and was used for everything below.

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), in random order. Medians of 5 runs. `v2026.6-38` is the published Linux build. [Data](compile-times.json)

| Program | Jobs | `v2026.6-38` | `v2026.6-39` |
|---|---:|---:|---:|
| goose-surf's engine | 4 | 601 | 635 |
| goose-surf's engine | 1 | 1,013 | 1,055 |
| wtime | 4 | 170 | 171 |
| wtime | 1 | 363 | 361 |
| scriptw | 4 | 165 | 158 |
| scriptw | 1 | 355 | 368 |
| `goosew` itself | 4 | 245 | 270 |
| `goosew` itself | 1 | 632 | 628 |

## Qualification

`scripts/qualify.py` did not run on this release's build. It is part of GitHub's checks of the release's pull request. The sources differ from those of PR 154 in the memory limits, the imports and the version. The imports changed after the release build. A build without the release's optimizations tested them: the rows with "imports".

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| `test_gosling`, `test_native_units`, `test_native_c_codegen`, `test_cli_outputs`, `test_job_counts`, `test_call_shrinks`, `test_wasm_word_views`, `test_incremental_cache`, `test_wasm_sroa_multivalue`, `test_wasm_jobs`, `test_v2026_5`, `test_v2026_6`, `test_frontend_scaling` | release | 221 run, passed, 7 skipped |
| `test_gosling`, `test_native_units`, `test_cli_outputs` | imports | passed |
| Contracts with gosling, Wasm and native, at two levels | imports | 4,291 of 4,646, and the [355 known differences](../../../../tests/conformance/gosling-gaps.json) |
| All 69 test scripts | PR 154 | passed |
