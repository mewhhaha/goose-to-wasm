# Snapshot 130 (`v2026.6-41`)

This release targets Goose `v2026.6`. It fixes an invalid module that `v2026.6-38` to `v2026.6-40` make when a text is returned from a generic function further out, and gives errors for about 30 kinds of wrong programs.

## Changes since `v2026.6-40`

- **Correct programs** ([PR 166](https://github.com/mewhhaha/goose-to-wasm/pull/166)): `return "x" from f` for a generic `f`, `return g()` with several results whose types aren't written, large global arrays in C, the order in which the parts of `format` are read, and constants that name others several times.
- **Wrong programs** (the same pull request): what C can't take, globals and sizes that need themselves, too few arguments, functions as values, and more, are errors. A script changed one word at a time in all test programs, about a million times, to find them.
- **Memory** ([PR 163](https://github.com/mewhhaha/goose-to-wasm/pull/163)): with more than 16 GiB, `--wasm-stack-reserve` is the room of each array.

## Bootstrap

Start from [Snapshot 129](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-40/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release131`. Clang came from conda-forge, with the same wrapper.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `adfd1503474e5bf1519a307d52fda157e921fd2b9cbaa3ff620dc12f2449d36a`. The profile's SHA-256 is `0382cfee32f53fd379213707a2ba9405d1576302a751f9a7d906a03946201fc9`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `ccd605f2a97cc72dd5a370b38f8d0eb80004179600a3748b053e1b1239094e26`). That program is the older compiler alone. `python3 scripts/bootstrap.py --verify --cc clang-23` adds gosling, compiled without a profile (`goosew` SHA-256 `b85a03491bce68426745d4309705a37b2ad235279a912a518c2cde5cde0fb25b`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), in random order. Medians of 5 runs. `v2026.6-40` is the published Linux build. The machine was slower and less even than the one of Snapshot 129, so compare the columns and not the two records. The differences are within what repeated runs of one build differ. [Data](compile-times.json)

| Program | Jobs | `v2026.6-40` | `v2026.6-41` |
|---|---:|---:|---:|
| goose-surf's engine | 4 | 766 | 739 |
| goose-surf's engine | 1 | 1,577 | 1,561 |
| wtime | 4 | 92 | 89 |
| wtime | 1 | 129 | 170 |
| scriptw | 4 | 295 | 284 |
| scriptw | 1 | 588 | 642 |
| `goosew` itself | 4 | 502 | 478 |
| `goosew` itself | 1 | 1,337 | 1,158 |

## Qualification

`scripts/qualify.py` did not run on this release's build. It is part of GitHub's checks of the release's pull request.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| All 69 test scripts | release | passed |
| Contracts with gosling, Wasm, at level 2 | the same sources of gosling | 4,003 of 4,646, and the [643 known differences](../../../../tests/conformance/gosling-gaps.json) |
| 263 programs of the other projects | the same sources of gosling | 258 modules are byte for byte those of `v2026.6-40`. In the other five the parts of `format` are read at another moment |
