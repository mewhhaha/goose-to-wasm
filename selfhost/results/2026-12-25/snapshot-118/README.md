# Snapshot 118 (`v2026.6-29`)

This release targets Goose `v2026.6`. Programs that use the standard library's `json.parse` compile faster: scriptw takes about a quarter less time with several jobs and 11% less with one. The output is the same.

## Changes since `v2026.6-28`

- **Wasm was generated twice.** Code generation first leaves out the helpers for a growable array that a function builds beside its result, and starts again when a function needs them. `json.parse` always does. The compiler now predicts that from the functions' results. A wrong guess costs time, but doesn't change the output. ([PR 95](https://github.com/mewhhaha/goose-to-wasm/pull/95))

## Bootstrap

Start from [Snapshot 117](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-28/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../snapshot-114/README.md#bootstrap), with `build/release118`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `27d1dcf063e4500682818cc01e8ac5268aea393f41f215b0c1541bb783f43531`. The profile's SHA-256 is `69d365b8f3ec42ee6fea9327c4d4a00ab2c5b0b4bfc0b6222f9e0eea036e71a8`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `6925796be9fc70c3e39126fc3c4b72c57f2b22fd600bb8de053248a0c5bf0db6`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one four-core cloud machine, medians of 7 alternating runs. The first three are the published Linux builds, the last is this release's bootstrap. [Data](compile-times.json)

| Program | Jobs | `v2026.6-21` | `v2026.6-27` | `v2026.6-28` | `v2026.6-29` | Against `-28` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 462 | 321 | 252 | 264 | +5% |
| goose-surf's native host | 2 | 446 | 328 | 263 | 257 | −2% |
| goose-surf's native host | 1 | 547 | 448 | 374 | 381 | +2% |
| scriptw | 4 | 799 | 657 | 642 | 486 | −24% |
| scriptw | 2 | 805 | 849 | 850 | 619 | −27% |
| scriptw | 1 | 1,034 | 1,078 | 964 | 859 | −11% |
| `goosew` itself | 4 | 482 | 468 | 490 | 481 | −2% |
| `goosew` itself | 2 | 596 | 556 | 561 | 550 | −2% |
| `goosew` itself | 1 | 826 | 990 | 1,031 | 1,012 | −2% |

The flags are those of [Snapshot 116](../snapshot-116/README.md#compile-times). goose-surf's host and `goosew` don't use `json.parse`. Their differences are within what medians on this machine move between batches.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime, WABT and the published `wtime-aot` v0.18.55.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Conformance, native in three units | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 399 run, 11 skipped, none failed |
| Backend tests | 152 run, 4 skipped, none failed |
| Output compared with `v2026.6-28` | 10,885 builds, none differ |
