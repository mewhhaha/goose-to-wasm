# Snapshot 116 (`v2026.6-27`)

This release targets Goose `v2026.6`. Large programs compile in 11 to 51% less time than with `v2026.6-26`. The output is the same.

## Changes since `v2026.6-26`

- **Lost work on the second thread.** A program whose data stacks don't fit in one memory gets a warning since `v2026.6-22`. In programs of 32,768 syntax nodes and more, the back end runs on a second thread, and its finished output was dropped when it had any warning. The main thread then did the work again. It now keeps the output and repeats the warning. `goosew` itself is such a program.
- **Two scans that grew with the square of the program size.** The lifetime checker searched all types again for each function that nothing calls, which was 40% of compiling goose-surf's native host. Finding the functions that can unwind walked every body again in each round, which showed in scriptw.

## Bootstrap

Start from [Snapshot 115](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-26/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../snapshot-114/README.md#bootstrap), with `build/release116`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `18bd7bb9ba114564966937b2281e8e1abfe99f3172eede7f03d6d6020a29bfa7`. The profile's SHA-256 is `70782ed3cc8cef3489d1352884578716afcfe8caae3c8ae6241eac87e281abeb`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `15a2f9a3e47ab1488121881711287690afc3fc99cc5f0eab542ba87c05653e88`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one four-core cloud machine, medians of 11 alternating runs. The first three are the published Linux builds, the last is this release's bootstrap. [Data](compile-times.json)

| Program | Jobs | `v2026.6-21` | `v2026.6-24` | `v2026.6-26` | `v2026.6-27` | Against `-26` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 485 | 680 | 644 | 318 | −51% |
| goose-surf's native host | 2 | 437 | 653 | 633 | 320 | −50% |
| goose-surf's native host | 1 | 538 | 779 | 788 | 458 | −42% |
| scriptw | 4 | 900 | 906 | 942 | 743 | −21% |
| scriptw | 2 | 912 | 924 | 1,222 | 956 | −22% |
| scriptw | 1 | 1,054 | 1,125 | 1,337 | 1,142 | −15% |
| `goosew` itself | 4 | 501 | 737 | 800 | 501 | −37% |
| `goosew` itself | 2 | 665 | 918 | 996 | 617 | −38% |
| `goosew` itself | 1 | 927 | 927 | 1,309 | 1,169 | −11% |

goose-surf's host (`src/ks_host.goose`) and scriptw (`src/main.goose`) use `--wasm-sparse-stacks --wasm-bundled-host --wasm-max-pages 65536`. `goosew` uses `--wasm-max-pages 4194304`, which gives the warning.

With one job, scriptw and `goosew` take longer than with `v2026.6-21`. Most of that is the clean-up pass of `v2026.6-25`, which makes `-O2` Wasm 10% smaller. Medians on this machine move by up to 10% between batches.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime, WABT and the published `wtime-aot` v0.18.53.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Conformance, native in three units | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 399 run, 11 skipped, none failed |
| Backend tests | 152 run, 4 skipped, none failed |
| Output compared with `v2026.6-26` | 10,885 builds, none differ |

The two tests of the [parallel Wasm compiler](../../../wasm-jobs/README.md) first failed because its patch of `driver.goose` no longer applied. They pass with the refreshed patch.
