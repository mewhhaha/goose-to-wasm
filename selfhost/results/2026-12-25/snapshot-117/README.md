# Snapshot 117 (`v2026.6-28`)

This release targets Goose `v2026.6`. goose-surf's native host compiles in 15 to 22% less time than with `v2026.6-27`, and scriptw in 11% less with one job. The output is the same.

## Changes since `v2026.6-27`

- **The lifetime check started twice.** The lifetime checker used to put off array shrinks to the end, and began again when a program shrinks arrays inside recursive functions. It now handles each shrink where it stands. goose-surf's host and scriptw are such programs. ([PR 93](https://github.com/mewhhaha/goose-to-wasm/pull/93))
- **Each release measures itself.** The release workflow starts the benchmark that the graphs in the main README come from. ([PR 92](https://github.com/mewhhaha/goose-to-wasm/pull/92))

## Bootstrap

Start from [Snapshot 116](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-27/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../snapshot-114/README.md#bootstrap), with `build/release117`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `6fd5cf5ec646b14517c6e77670150f3fef2f069e0aac129620f8d3ff170ea4c5`. The profile's SHA-256 is `a5c00c5b4f6d0bedaca60ac0303358b3f4c5679bda8c4b2bffe77536cb925bf8`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `5bade6aacf94625266f0d0ea11211c170076c57c022a0b119445543557c95b9c`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one four-core cloud machine, medians of 11 alternating runs. The first three are the published Linux builds, the last is this release's bootstrap. [Data](compile-times.json)

| Program | Jobs | `v2026.6-21` | `v2026.6-26` | `v2026.6-27` | `v2026.6-28` | Against `-27` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 495 | 664 | 326 | 264 | −19% |
| goose-surf's native host | 2 | 464 | 637 | 334 | 259 | −22% |
| goose-surf's native host | 1 | 546 | 743 | 452 | 384 | −15% |
| scriptw | 4 | 831 | 874 | 673 | 661 | −2% |
| scriptw | 2 | 839 | 1,065 | 863 | 858 | −1% |
| scriptw | 1 | 993 | 1,259 | 1,078 | 956 | −11% |
| `goosew` itself | 4 | 476 | 701 | 462 | 470 | +2% |
| `goosew` itself | 2 | 592 | 905 | 559 | 558 | 0% |
| `goosew` itself | 1 | 827 | 983 | 981 | 1,010 | +3% |

The flags are those of [Snapshot 116](../snapshot-116/README.md#compile-times). `goosew` doesn't shrink arrays inside recursion, so it gains nothing. Its 2 to 3% are within what medians on this machine move between batches.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime, WABT and the published `wtime-aot` v0.18.54.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Conformance, native in three units | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 399 run, 11 skipped, none failed |
| Backend tests | 152 run, 4 skipped, none failed |
| Output compared with `v2026.6-27` | 10,885 builds, none differ |
