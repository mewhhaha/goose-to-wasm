# Snapshot 125 (`v2026.6-36`)

This release targets Goose `v2026.6`. It compiles some very large programs nearly ten times faster with several jobs, and refuses an index whose function shortens the array it indexes.

## Changes since `v2026.6-35`

- **Checks of very large programs** ([PR 131](https://github.com/mewhhaha/goose-to-wasm/pull/131)). The checks of linear values went through all variables of the program at every branch. A lifetime summary forgot which field owned an array that a function shortens, so that the whole check ran again without summaries. Threads checked callers again that only one thread can check.
- **`a[f(x)]` where `f` shortens `a`** ([PR 132](https://github.com/mewhhaha/goose-to-wasm/pull/132)) is an error. It could read or write past the array's end.
- **A carriage return at the end of the input** stays in the last line that `read_line` returns ([PR 127](https://github.com/mewhhaha/goose-to-wasm/pull/127)).
- **`--wasm-word-reserve`** gives the first word array of `--wasm-word-views` more room ([PR 123](https://github.com/mewhhaha/goose-to-wasm/pull/123)). Regions no longer overlap when the reserve is no power of two ([PR 128](https://github.com/mewhhaha/goose-to-wasm/pull/128)).
- [PR 124](https://github.com/mewhhaha/goose-to-wasm/pull/124), [125](https://github.com/mewhhaha/goose-to-wasm/pull/125), [126](https://github.com/mewhhaha/goose-to-wasm/pull/126) and [129](https://github.com/mewhhaha/goose-to-wasm/pull/129) change builds and tests only. [PR 130](https://github.com/mewhhaha/goose-to-wasm/pull/130) adds an [experiment](../../../../experiments/gosling/README.md) that the release doesn't use.

## Bootstrap

Start from [Snapshot 124](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-35/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release126`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `3443880862a0749bf3147436257a666b9acf94f4ae4f3a7f1920ac44fc31cee2`. The profile's SHA-256 is `685becc4cd80586d30cfbf335fbf7404f9526565c288b36d820e3ff7fadb1c6f`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `bf2939a0adbfb2acad9e34bd7c1cd054c0a520fa7e51e397bffea8b7ac0d8ff6`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), in random order. Medians of 7 runs, for the browser engine of 3 (2 for `v2026.6-35`). `v2026.6-18` and `v2026.6-35` are the published Linux builds, `v2026.6-36` is the release bootstrap. The row `goosew` itself compiles the sources of `v2026.6-2`. `v2026.6-18` was not measured on the browser engine. goose-surf is newer and larger than in the tables of earlier releases. [Data](compile-times.json)

| Program | Jobs | `v2026.6-18` | `v2026.6-35` | `v2026.6-36` | Against `-35` | Against `-18` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's browser engine | 4 | – | 25,514 | 2,578 | −90% | – |
| goose-surf's browser engine | 2 | – | 25,110 | 2,612 | −90% | – |
| goose-surf's browser engine | 1 | – | 5,662 | 3,325 | −41% | – |
| goose-surf's native host | 4 | 944 | 2,028 | 542 | −73% | −43% |
| goose-surf's native host | 2 | 906 | 2,048 | 561 | −73% | −38% |
| goose-surf's native host | 1 | 1,120 | 775 | 795 | +3% | −29% |
| scriptw | 4 | 746 | 375 | 376 | +0% | −50% |
| scriptw | 2 | 781 | 504 | 522 | +4% | −33% |
| scriptw | 1 | 879 | 802 | 815 | +2% | −7% |
| `goosew` itself | 4 | 331 | 304 | 303 | −0% | −8% |
| `goosew` itself | 2 | 430 | 415 | 422 | +2% | −2% |
| `goosew` itself | 1 | 601 | 706 | 706 | −0% | +17% |

Differences of up to 5 to 10% are noise on this machine.

## Qualification

`scripts/qualify.py` did not run on this release's build. It is part of GitHub's checks of the release's pull request.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| One job of a development build against two runs of the release with four | release | 5,396 test files as Wasm and C, output and messages equal |
| `test_job_counts`, `test_call_shrinks`, `test_wasm_word_views`, `test_frontend_scaling`, `test_incremental_cache`, `test_wasm_sroa_multivalue` | release | 102 run, passed, 1 skipped |
| All unit tests, native checks, 4,799 WebAssembly contracts on V8 | PR 132 | passed |
| 7,145 random programs with references, loops and dictionaries | PR 132 | none refused that the release before accepts |
| The 263 Goose programs of 12 other projects | PR 132 | all compile |
