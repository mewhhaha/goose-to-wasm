# Snapshot 126 (`v2026.6-37`)

This release targets Goose `v2026.6`. Native threads copy arrays inside messages in one piece.

## Changes since `v2026.6-36`

- **Messages between threads** ([PR 135](https://github.com/mewhhaha/goose-to-wasm/pull/135)). Writing a message into its queue image, and reading it back, called a checked copy for each element. An array or slice whose elements are their own image now moves in one copy. This concerns C output only.
- [PR 134](https://github.com/mewhhaha/goose-to-wasm/pull/134) and [136](https://github.com/mewhhaha/goose-to-wasm/pull/136) change an [experiment](../../../../experiments/gosling/README.md) that the release doesn't use.

## Bootstrap

Start from [Snapshot 125](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-36/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release127`. Clang came from the [LLVM release](https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.0), with the same wrapper.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `f7e4094dc02afb022a36cb5b9688982ee1ada41e593c0cc5ab26ac7dd8c8cbf5`. The profile's SHA-256 is `e029f59dabd0d3dd27013effe43b1f10a59f966d8547f7702800fe4df6a4c08f`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `1357bf113c71526f6fbacae4d63eff864613ca3ca5372573567ec415137035b4`).

## Messages

One thread sends itself a message with 100,000 bytes and receives it, 2,000 times. Development build against the published `v2026.6-35`, both compiled with Clang 18 at `-O2`.

| | `v2026.6-35` | with PR 135 |
|---|---:|---:|
| Round trip | 39.9 µs | 14.9 µs |
| [dd](https://github.com/mewhhaha/dd)'s analytics site, CPU per request | 668 µs | 628 µs |
| dd's blog site, CPU per request | 193.2 µs | 193.3 µs |

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), in random order. Medians of 7 runs. `v2026.6-36` is the published Linux build, `v2026.6-37` is the release bootstrap. [Data](compile-times.json)

| Program | Jobs | `v2026.6-36` | `v2026.6-37` | Change |
|---|---:|---:|---:|---:|
| scriptw | 4 | 313 | 327 | +5% |
| scriptw | 1 | 635 | 617 | −3% |
| `goosew` itself | 4 | 340 | 327 | −4% |
| `goosew` itself | 1 | 750 | 819 | +9% |

Differences of up to 5 to 10% are noise on this machine. Nothing that compiles Wasm has changed.

## Qualification

`scripts/qualify.py` did not run on this release's build. It is part of GitHub's checks of the release's pull request.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| `v2026.6-36` against the release on all examples and fixtures, `-O2`, two jobs | release | 2,085 files, 1,451 compile, Wasm byte-identical, messages equal except for installation paths |
| `test_native_units`, `test_native_c_codegen`, `test_cli_outputs`, `test_job_counts`, `test_call_shrinks`, `test_wasm_word_views`, `test_incremental_cache`, `test_wasm_sroa_multivalue`, `test_wasm_jobs`, `test_v2026_5`, `test_v2026_6` | release | 188 run, passed, 7 skipped |
| `test_frontend_scaling` | release | passed |
| GitHub's `qualify`, `differential` and `hosts` | PR 135 | passed |
