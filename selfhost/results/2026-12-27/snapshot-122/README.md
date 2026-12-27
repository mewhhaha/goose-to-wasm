# Snapshot 122 (`v2026.6-33`)

This release targets Goose `v2026.6`. It compiles programs with large texts faster on several cores: scriptw takes 9% less time with four jobs. The compiled programs are the same as with `v2026.6-32`.

## Changes since `v2026.6-32`

- **Threads no longer run out of room** ([PR 112](https://github.com/mewhhaha/goose-to-wasm/pull/112)). Each thread wrote into buffers sized by the number of nodes in its functions. scriptw has a function with about 1 MB of text, which didn't fit, and then all functions were done again on one thread. The buffers now have room for texts. A function that still doesn't fit is done again alone.
- **More work runs on every thread.** The scan before the function bodies has room for all it finds, and the walk that finds functions which a nonlocal return may leave is shared between threads.

## Bootstrap

Start from [Snapshot 121](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-32/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release123`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `ee21beebd69e0ab5d5eb6974f93fa7bf4a4871af0d3a5b008a75d51ea8b1c92a`. The profile's SHA-256 is `8336d886f2d1fd59360444ed448942e601b4ea592dbf3534224d5d0bd556de01`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `d8c90da0ff1d987959a0974a51650ecf74b4b3bbdcb22def1fa6f3adad525cf3`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one four-core cloud machine, medians of 13 runs in random order. `v2026.6-18` and `v2026.6-32` are the published Linux builds, `v2026.6-33` is the release bootstrap. The row `goosew` itself compiles the sources of `v2026.6-2`, so that only the compiler differs between columns. [Data](compile-times.json)

| Program | Jobs | `v2026.6-18` | `v2026.6-32` | `v2026.6-33` | Against `-32` | Against `-18` |
|---|---:|---:|---:|---:|---:|---:|
| scriptw | 4 | 744 | 423 | 386 | −9% | −48% |
| scriptw | 2 | 752 | 546 | 515 | −6% | −31% |
| scriptw | 1 | 906 | 784 | 815 | +4% | −10% |
| goose-surf's native host | 4 | 421 | 223 | 225 | +1% | −46% |
| goose-surf's native host | 2 | 399 | 234 | 235 | +1% | −41% |
| goose-surf's native host | 1 | 493 | 352 | 358 | +2% | −27% |
| `goosew` itself | 4 | 356 | 307 | 310 | +1% | −13% |
| `goosew` itself | 2 | 445 | 407 | 402 | −1% | −10% |
| `goosew` itself | 1 | 592 | 712 | 699 | −2% | +18% |

Take differences of up to 3% as noise. scriptw with one job was measured again with 21 runs: the median is 4% higher than with `v2026.6-32` (830 and 795 ms), the fastest run 1% lower (710 and 716 ms). With one job, `goosew` itself still takes longer than with `v2026.6-18`. The [clean-up pass over finished functions](../../2026-12-25/tidy-wasm/README.md) from `v2026.6-25` is most of that.

More jobs need more memory. scriptw takes 360 MB at its peak with one job and 729 MB with four (`v2026.6-32`: 360 and 750 MB, `v2026.6-18`: 356 and 555 MB).

## Qualification

`scripts/qualify.py` did not run on this release's build. It gives the same output as `v2026.6-32`, whose [record](../../2026-12-26/snapshot-121/README.md#qualification) has the conformance results. GitHub's qualification job passed on the commit that this release starts from.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| Same bytes and messages as the published `v2026.6-32` | release | 5,396 test files at `-O0`, `-O2`, `-O2` with 64-bit memory and as C, none differ except in the path of the standard library, which 6 C files contain |
| Same bytes with 1, 2, 4 and 8 jobs as `v2026.6-32` with one | release | scriptw, goose-surf's host and browser, `goosew` |
| `test_job_counts`, the array tests (`test_wasm_sroa_multivalue`) and `test_cli_outputs` with Wasmtime 50.0.1 | release | 86 run, 5 skipped, passed |
