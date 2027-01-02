# Snapshot 129 (`v2026.6-40`)

This release targets Goose `v2026.6`. It fixes an invalid module that `v2026.6-38` and `v2026.6-39` can make with several jobs, and [gosling](../../../../gosling/README.md) compiles every correct test program.

## Changes since `v2026.6-39`

- **Jobs** ([PR 160](https://github.com/mewhhaha/goose-to-wasm/pull/160)): what the processes look up without the lock is written before anything leads to it. Before, one could read a function's type too early, as `()->()`. With 1 ms between the two stores, the old sources gave an invalid module for goose-surf's engine in 2 of 3 compiles, the new ones the same valid module each time.
- **Every correct test program** ([PR 158](https://github.com/mewhhaha/goose-to-wasm/pull/158)): bytes of every kind of element, writes through a reference to a `let` outside of functions, and errors that name the caller's line. An enum with arrays in two variants, where an earlier one names a later, larger one, is no longer laid out too small.
- **Packages from git and wrong programs** ([PR 159](https://github.com/mewhhaha/goose-to-wasm/pull/159)): `import name from "..."` is complete, and a `match` that leaves values out and other wrong programs are refused. `qput` of a variant without fields arrives, threads have the constants that are filled at the start, and a constant can't be changed through a rebound reference.

## Bootstrap

Start from [Snapshot 128](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-39/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release130`. Clang came from conda-forge, with the same wrapper.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `8e1e952250ac989aeaafa1c38792e5cf8b4cbf7fb22888e4e6c57345585760d9`. The profile's SHA-256 is `54f4d972631c2d1fe89f535c176dabbf9bb4a9c33f22452e9cf52f1c79a3f12f`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `9037536331ed800eebf7c62cb1a9397a0603ded635583b8ecf653fe044d2676c`). That program is the older compiler alone. `python3 scripts/bootstrap.py --verify --cc clang-23` adds gosling, compiled without a profile (`goosew` SHA-256 `5af6352bb1cf96394b4f59fb1d50ceb84d3bbe2077db6542b1fd86b1855a9a97`). Everything below ran with the same sources before the folder names of packages from git became shorter ([PR 162](https://github.com/mewhhaha/goose-to-wasm/pull/162), `goosew` SHA-256 `c46dddec706858016a2d3fa79143fa390f29bfaca3c4063c43d63aa8b12a3d76`). `test_gosling` ran again after that.

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), in random order. Medians of 5 runs. `v2026.6-39` is the published Linux build. "wtime" is its command line program here, smaller than the program in Snapshot 128's table. [Data](compile-times.json)

| Program | Jobs | `v2026.6-39` | `v2026.6-40` |
|---|---:|---:|---:|
| goose-surf's engine | 4 | 575 | 585 |
| goose-surf's engine | 1 | 987 | 991 |
| wtime | 4 | 46 | 44 |
| wtime | 1 | 79 | 78 |
| scriptw | 4 | 152 | 152 |
| scriptw | 1 | 349 | 351 |
| `goosew` itself | 4 | 237 | 242 |
| `goosew` itself | 1 | 604 | 611 |

## Qualification

`scripts/qualify.py` did not run on this release's build. It is part of GitHub's checks of the release's pull request. Every row with "release" ran on the release build of these sources.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| `test_gosling`, `test_native_units`, `test_native_c_codegen`, `test_cli_outputs`, `test_job_counts`, `test_call_shrinks`, `test_wasm_word_views`, `test_incremental_cache`, `test_wasm_sroa_multivalue`, `test_wasm_jobs`, `test_v2026_5`, `test_v2026_6`, `test_frontend_scaling` | release | 239 run, passed, 7 skipped |
| Contracts with gosling, Wasm and native, at two levels | release | 4,442 of 4,646, and the [204 known differences](../../../../tests/conformance/gosling-gaps.json) |
| Programs of the other projects | PR 160 | 31 modules byte for byte as with PR 159, with one job and with four |
