# Snapshot 123 (`v2026.6-34`)

This release targets Goose `v2026.6`. It checks more lifetimes on several threads, so goose-surf's native host takes 37% less time with four jobs and 32% less with one. It also refuses some programs with dangling references that earlier releases accepted.

## Changes since `v2026.6-33`

- **More lifetimes are proven on several threads** ([PR 117](https://github.com/mewhhaha/goose-to-wasm/pull/117)). The lifetime check first proves functions from summaries, on several threads. A function it can't prove goes through the full check on one thread, and so does everything that calls it. 26 of the 1,530 functions of goose-surf's host were like that, and now none are.
- **Programs that read a cleared array are refused.** A loop that sets a reference again was checked only with what the reference led to before (since `v2026.6-18` or earlier). A slice returned from a function could lose that it leads into a `[>..<]` array (`v2026.6-30` to `v2026.6-33`).
- **Some correct programs are refused too**, as upstream does: a loop with a reference that may lead into either of two arrays of one struct, while a third array of that struct shrinks.
- **Text is read faster with `--wasm-word-views`** ([PR 116](https://github.com/mewhhaha/goose-to-wasm/pull/116)). The most used global `u8` array now has the memory below 2 GiB. The other array had it before.

## Bootstrap

Start from [Snapshot 122](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-33/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release124`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `a7e1449e1543776638c505eaa667b3de4a32cdcadbc6fc29cd291bf944133c2d`. The profile's SHA-256 is `7e19bb693c19b2bfe2f2e59d977196e4b5352769aeb965e949f9f5d39123004e`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `39052c4368b1a5971da1a8e36e2cfa9bf8a4ed9196159805b1809baf190a5f7d`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), medians of 13 runs in random order. `v2026.6-18` and `v2026.6-33` are the published Linux builds, `v2026.6-34` is the release bootstrap. The row `goosew` itself compiles the sources of `v2026.6-2`, so that only the compiler differs between columns. [Data](compile-times.json)

| Program | Jobs | `v2026.6-18` | `v2026.6-33` | `v2026.6-34` | Against `-33` | Against `-18` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 470 | 258 | 163 | −37% | −65% |
| goose-surf's native host | 2 | 452 | 261 | 190 | −27% | −58% |
| goose-surf's native host | 1 | 539 | 394 | 268 | −32% | −50% |
| scriptw | 4 | 866 | 440 | 420 | −4% | −51% |
| scriptw | 2 | 831 | 581 | 579 | 0% | −30% |
| scriptw | 1 | 1065 | 933 | 884 | −5% | −17% |
| `goosew` itself | 4 | 382 | 345 | 348 | +1% | −9% |
| `goosew` itself | 2 | 475 | 453 | 458 | +1% | −4% |
| `goosew` itself | 1 | 650 | 757 | 785 | +4% | +21% |

Take differences of up to 5% as noise. scriptw and `goosew` itself are level with `v2026.6-33`. With one job, `goosew` itself still takes longer than with `v2026.6-18`. The [clean-up pass over finished functions](../../2026-12-25/tidy-wasm/README.md) from `v2026.6-25` is most of that.

goose-surf's host needs less memory: 116 MB with one job and 247 MB with four (`v2026.6-33`: 156 and 295 MB). scriptw takes 358 and 750 MB (`v2026.6-33`: 359 and 740 MB).

## Qualification

`scripts/qualify.py` did not run on this release's build. It gives the same output as `v2026.6-33` for all test files below. The last full run on this machine was for [Snapshot 121](../../2026-12-26/snapshot-121/README.md#qualification). PR 116 ran it again for its change, but nobody has run it for PR 117 yet: GitHub's run on that commit was still waiting when this was written.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| Same bytes as the published `v2026.6-33` | release | 5,396 test files at `-O0`, `-O2`, `-O2` with 64-bit memory and as C, none differ except in the path of the standard library, which 6 C files contain. 34 programs with errors get other error text, which PR 117 describes |
| Same bytes with 1, 2, 4 and 8 jobs as `v2026.6-33` with one | release | scriptw, goose-surf's host and browser, `goosew` |
| `test_job_counts`, `test_wasm_sroa_multivalue`, `test_call_shrinks`, `test_wasm_word_views` and `test_cli_outputs` with Wasmtime 50.0.1 | release | 106 run, 5 skipped, passed |
| Random programs about references, each accepted one run step by step | PR 117 | 86,000 programs, no accepted one reads a cleared array. `v2026.6-33` accepts 31 such programs |
