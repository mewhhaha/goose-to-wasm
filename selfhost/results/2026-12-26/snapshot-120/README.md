# Snapshot 120 (`v2026.6-31`)

This release targets Goose `v2026.6`. The types of functions are checked on several threads. The output and the messages are the same for any number of jobs.

## Changes since `v2026.6-30`

All are in [PR 104](https://github.com/mewhhaha/goose-to-wasm/pull/104).

- **Function bodies are checked on several threads** (`selfhost/checker_threads.goose`). Functions that name each other in a circle form a unit, and a unit is checked after the units it names. Each function records what it needed, and the records are followed from the roots of the program, which gives the order that one thread would have had.
- **One thread checks again** when a program has an error, and in a few rare cases: a global slice that a function points elsewhere, a return from another function, `alloc_index` on a pool that only a caller knows. That is 55 of 2,334 valid test programs, all small. Linear values, coroutines, C output, `--dump-ir`, `--wasm-debug-map` and watch sessions never use the threads here.
- **Unused helper functions are left out.** Whether a module needs a helper is decided by the types that its own data and code have, not by all types the checker met. 284 of 2,334 valid test programs change at `-O2`, and scriptw is 1.7 KB smaller.
- **The name section** calls made functions `__goose_operation` and `__goose_render`, without the number behind them, which now differs from run to run.

## Bootstrap

Start from [Snapshot 119](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-30/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release121`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `f15ec1bdfdcd4f471ea0cdd5d97340ef42d6971a855703c336206ab7a1b42b43`. The profile's SHA-256 is `521721bcf9a872f1bba53d85e2c48d7f5564564c1e1cf6f027fe10ed8bf17fd2`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `2fe48c594288c5ef3d0e239aee3e954e4b40ecfbe2bec4335dd45f0d6d8eaafc`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one four-core cloud machine, medians of 13 alternating runs. `v2026.6-18` is the published Linux build, the others are release bootstraps. [Data](compile-times.json)

| Program | Jobs | `v2026.6-18` | `v2026.6-30` | `v2026.6-31` | Against `-30` | Against `-18` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 549 | 300 | 303 | +1% | −45% |
| goose-surf's native host | 2 | 528 | 308 | 297 | −3% | −44% |
| goose-surf's native host | 1 | 722 | 473 | 479 | +1% | −34% |
| scriptw | 4 | 935 | 556 | 528 | −5% | −44% |
| scriptw | 2 | 945 | 670 | 654 | −2% | −31% |
| scriptw | 1 | 1095 | 992 | 1000 | +1% | −9% |
| `goosew` itself | 4 | 462 | 428 | 395 | −8% | −14% |
| `goosew` itself | 2 | 609 | 501 | 509 | +2% | −16% |
| `goosew` itself | 1 | 935 | 851 | 824 | −3% | −12% |

The machine was busier than for Snapshot 119, so compare within a row only, and take differences of up to 3% as noise. The rows with one job vary most: the fastest runs of `goosew` itself were 720 ms with `v2026.6-18` and 749 with this release.

Type checking was 6 to 27% of these compiles, which limits what this can give. In goose-surf's host most functions are in one circle, so one thread checks them (`CHECK_WORTH`). More than four cores were not measured.

## Qualification

`scripts/qualify.py` ran on f3dc09b3, the commit before the last one of PR 104. Four tests failed. The last commit fixes them, and they passed when run again. The whole script did not run again on the release's sources. Instead, the release build was compared with the qualified one: it gives the same bytes and messages for all test programs.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| Conformance | f3dc09b3 | 11,787 / 11,787 passed |
| Conformance, native in three units | f3dc09b3 | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | f3dc09b3 | 4,799 / 4,799 passed |
| Unit and backend tests | f3dc09b3 | 570 run, 15 skipped, 4 failed |
| The 4 failed tests, and the rest of 10 test files that cover what changed since | release | 180 run, 8 skipped, none failed |
| Same bytes and messages as f3dc09b3 | release | 5,396 test files at `-O0 --debug`, `-O1` and `-O2`, none differ |
| Same bytes with 1, 2, 3, 4 and 8 jobs | release | scriptw, goose-surf's host and browser, `goosew` |
| Same bytes and messages on several threads in small programs | 640dbdf5 | 5,396 test files at the same three levels with 1, 2, 4 and 8 jobs, none differ |
| Programs with misspelled names, one job against four | 640dbdf5 and earlier | about 200,000, none differ |
| ThreadSanitizer | 640dbdf5 | 5,396 test files, only intended races |
| GitHub: conformance, self-hosting, hosts on Linux, ARM64 and macOS | 640dbdf5 | passed |

640dbdf5 is the last commit of PR 104. The release changes only the version number after it. For the rows on several threads, a build with low thresholds uses them in programs of any size.
