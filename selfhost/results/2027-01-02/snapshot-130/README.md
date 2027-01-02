# Snapshot 130 (`v2026.6-41`)

This release targets Goose `v2026.6`. It fixes wrong results that `v2026.6-38` to `v2026.6-40` can give when functions return several arrays or call themselves very deeply, and gives errors for about 30 kinds of wrong programs.

## Changes since `v2026.6-40`

- **Several arrays and references** ([PR 168](https://github.com/mewhhaha/goose-to-wasm/pull/168)): `return f(x), g(y)` with arrays, a second `return` or `break` with arrays in a function compiled into its caller, and references through type parameters.
- **Deep recursion** ([PR 167](https://github.com/mewhhaha/goose-to-wasm/pull/167)): in a 32-bit module, arrays of functions that call themselves very deeply no longer write over other memory. The program stops with a message when there is no more room.
- **The older compiler** ([PR 164](https://github.com/mewhhaha/goose-to-wasm/pull/164)) runs only when asked for, for the few options gosling lacks, and when gosling itself stops with a fault.
- **Correct programs** ([PR 166](https://github.com/mewhhaha/goose-to-wasm/pull/166)): `return "x" from f` for a generic `f`, `return g()` with several results whose types aren't written, large global arrays in C, the order in which the parts of `format` are read, and constants that name others several times.
- **Wrong programs** (the same pull request): what C can't take, globals and sizes that need themselves, too few arguments, functions as values, and more, are errors. A script changed one word at a time in all test programs, about a million times, to find them.
- **Memory** ([PR 163](https://github.com/mewhhaha/goose-to-wasm/pull/163)): with more than 16 GiB, `--wasm-stack-reserve` is the room of each array.

## Bootstrap

Start from [Snapshot 129](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-40/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release131`. Clang came from conda-forge, with the same wrapper.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `adfd1503474e5bf1519a307d52fda157e921fd2b9cbaa3ff620dc12f2449d36a`. The profile's SHA-256 is `0382cfee32f53fd379213707a2ba9405d1576302a751f9a7d906a03946201fc9`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `ccd605f2a97cc72dd5a370b38f8d0eb80004179600a3748b053e1b1239094e26`). That program is the older compiler alone. `python3 scripts/bootstrap.py --verify --cc clang-23` adds gosling, compiled without a profile (`goosew` SHA-256 `3def1aa4d5073b7008c474914a2068331052828ca0441fee003c279072369103`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs, in random order. Medians of 5 runs. `v2026.6-40` is the published Linux build. "Gooselix" is the editor in [mewhhaha/gooselix](https://github.com/mewhhaha/gooselix), "wtime" its command line program. The machine isn't the one of Snapshot 129. [Data](compile-times.json)

| Program | Jobs | `v2026.6-40` | `v2026.6-41` |
|---|---:|---:|---:|
| Gooselix | 4 | 800 | 668 |
| Gooselix | 1 | 1,264 | 1,080 |
| wtime | 4 | 70 | 71 |
| wtime | 1 | 166 | 118 |
| `goosew` itself | 4 | 434 | 431 |
| `goosew` itself | 1 | 957 | 925 |

## Qualification

`scripts/qualify.py` did not run on this release's build. It is part of GitHub's checks of the release's pull request.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| 69 test scripts | release | 68 passed. `test_wasm_jobs` fails as it does with `v2026.6-40`. It tests an [experiment](../../../wasm-jobs) with the memory layout of the older compiler, and GitHub skips it, because WABT isn't there |
| Contracts with gosling, Wasm, at level 2 | PR 168 | 4,003 of 4,646, and the [643 known differences](../../../../tests/conformance/gosling-gaps.json) |
| 3,360 random programs with several results, structs, references and blocks | PR 168 | the same results as with the older compiler |
| 263 programs of the other projects | PR 168 | all compile |
