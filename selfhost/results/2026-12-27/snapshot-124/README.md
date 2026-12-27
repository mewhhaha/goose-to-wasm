# Snapshot 124 (`v2026.6-35`)

This release targets Goose `v2026.6`. It fixes embedded files that `v2026.6-31` to `v2026.6-34` could mix up without a message, and output that differed from run to run since `v2026.6-32`. Both happened only with more than one job.

## Changes since `v2026.6-34`

[PR 120](https://github.com/mewhhaha/goose-to-wasm/pull/120):

- **Threads add embedded files under a lock.** Functions of programs from 32,768 nodes are checked on several threads. Two threads that met `embed_file` or `embed_shader` at the same time both wrote to the program's text. The compiler crashed with "slice bounds out of range", or a string got a part of another file. In pen, 14 to 19 of 20 compiles of the browser programs crashed, and 6 of 9 builds of the player held a wrong shader.
- **Each optimizer thread has its own list of small arrays.** With a shared list, an array was sometimes not replaced by variables, so the module differed with the same results. The compiler could also crash with "index 1 out of bounds".
- **Whether a call may still be inlined into a loop** no longer depends on what another thread has worked out so far. ThreadSanitizer led to this one, no program is known that it changed.

## Bootstrap

Start from [Snapshot 123](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-34/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release125`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `6dd6a988a4c5c5684b0297ca4ef0869ba70e561a368e0e5f4f378fa08838ad10`. The profile's SHA-256 is `915f2c5ad6ffe15b99c58add10a46507a2c814fc34ce4a937459a05ce1088811`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `1a9e0f5414053c2a057fdc366f69ab8d9f402596f954d8d76cf0ff6f337d5362`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one cloud machine with four virtual CPUs (two cores), medians of 13 runs in random order. `v2026.6-18` and `v2026.6-34` are the published Linux builds, `v2026.6-35` is the release bootstrap. The row `goosew` itself compiles the sources of `v2026.6-2`, so that only the compiler differs between columns. [Data](compile-times.json)

| Program | Jobs | `v2026.6-18` | `v2026.6-34` | `v2026.6-35` | Against `-34` | Against `-18` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 450 | 163 | 153 | −6% | −66% |
| goose-surf's native host | 2 | 448 | 181 | 172 | −5% | −62% |
| goose-surf's native host | 1 | 528 | 265 | 266 | 0% | −50% |
| scriptw | 4 | 828 | 413 | 412 | 0% | −50% |
| scriptw | 2 | 861 | 557 | 555 | 0% | −36% |
| scriptw | 1 | 1022 | 864 | 853 | −1% | −17% |
| `goosew` itself | 4 | 362 | 340 | 332 | −2% | −8% |
| `goosew` itself | 2 | 468 | 432 | 446 | +3% | −5% |
| `goosew` itself | 1 | 631 | 762 | 755 | −1% | +20% |

All rows are level with `v2026.6-34`: differences of up to 5 to 10% are noise on this machine.

## Qualification

`scripts/qualify.py` did not run on this release's build. GitHub's run passed for `v2026.6-34`. The change is small, and one job gives the same output as before for all test files.

| Check | On | Result |
|---|---|---|
| Bootstrap fixed point | release | passed |
| Same bytes as the published `v2026.6-34`, one job | release | 5,396 test files at `-O0`, `-O2`, `-O2` with 64-bit memory and as C, none differ except in the path of the standard library, which 6 C files contain |
| Repeated compiles with four jobs | release | pen's browser programs 40 of 40 succeed, its player 12 of 12 equal. goose-webrtc's two reduced programs 32 of 32 equal, with one to four jobs |
| Every program on several threads: one job against three runs with four | PR 120, low thresholds | 5,396 test files as Wasm and C, output and messages equal |
| goose-surf's host and browser, scriptw: one job against 25 runs with four | PR 120 | equal |
| ThreadSanitizer | PR 120 | 5,396 test files, pen, goose-surf's host and scriptw. The reports that are left were read and have no effect on the output |
| `test_job_counts`, `test_wasm_sroa_multivalue`, `test_call_shrinks` and `test_wasm_word_views` | release | 45 run, passed |
