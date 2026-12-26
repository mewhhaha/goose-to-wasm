# Snapshot 119 (`v2026.6-30`)

This release targets Goose `v2026.6`. Large programs compile faster with several jobs: with four, `goosew` compiles itself 2.1 times as fast as with one and takes 16% less time than `v2026.6-29`. The output is the same for any number of jobs.

## Changes since `v2026.6-29`

[PR 99](https://github.com/mewhhaha/goose-to-wasm/pull/99) has most of it, [PR 97](https://github.com/mewhhaha/goose-to-wasm/pull/97) the last point. The pull request of this release adds the third.

- **Functions are optimized on several threads.** `opt_plan_units` groups a function, the functions nested in it and the callees that call back into a unit, and orders the units by levels. A callee is finished before its callers, whatever the number of threads.
- **Most lifetimes are proven from summaries of functions** (`life_mod_*`) instead of walking every call again. All imports are found before parsing, so that one round parses every file.
- **More summaries, and memory asked for ahead of time.** A function that passes a local struct with references to a function that stores a reference to the struct now has a summary too. That adds 129 functions of `goosew`, among them the type checker's largest recursive group. The walk over a struct's fields that this needs takes at most 16,384 steps, so that structs that refer to each other several times can't make it take exponential time. Type checking asks for nodes and tokens before it reads them (`check_ahead`), which takes 9 of 93 ms off checking function bodies.
- **A nested function that uses outer variables and is passed by name to a generic function** gave invalid Wasm, or a crash in C, at `-O1` and `-O2`. Every release since at least `v2026.6-18` has this.
- **References into arrays that a call shrinks** are refused in three cases that were accepted: `f(a[0], a.pop())` when `f` takes a reference, references that a callee stores, and shrinking through nested references.
- **Misspelled names and types** no longer crash the compiler.
- **`--wasm-debug-map`** ([PR 100](https://github.com/mewhhaha/goose-to-wasm/pull/100), [PR 102](https://github.com/mewhhaha/goose-to-wasm/pull/102)) adds [debugger stops](../../../../docs/WASM_DEBUG_MAP.md) to `-O0` Wasm.

## Bootstrap

Start from [Snapshot 118](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-29/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64. The commands are those of [Snapshot 114](../../2026-12-25/snapshot-114/README.md#bootstrap), with `build/release119`.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `cd8911182ef2098595d1b988c154e77e78fd30b69861324ae65a8474804e1842`. The profile's SHA-256 is `cbacf4bebc8d05f7a32f7e814f8ceca444ab37e31ca1a558475e0d529829196b`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `c172dbb502007de23ef8db935fa43bd320a891a3e66421cceba66eb20ef17c11`).

## Compile times

Milliseconds to compile to Wasm64 at `-O2` on one four-core cloud machine, medians of 15 alternating runs. The first two are the published Linux builds, the last is a release bootstrap from before the step limit above. Nine more runs with the step limit were within 3% of these. [Data](compile-times.json)

| Program | Jobs | `v2026.6-18` | `v2026.6-29` | `v2026.6-30` | Against `-29` | Against `-18` |
|---|---:|---:|---:|---:|---:|---:|
| goose-surf's native host | 4 | 472 | 281 | 267 | −5% | −43% |
| goose-surf's native host | 2 | 471 | 275 | 271 | −1% | −42% |
| goose-surf's native host | 1 | 567 | 414 | 413 | 0% | −27% |
| scriptw | 4 | 811 | 511 | 474 | −7% | −41% |
| scriptw | 2 | 824 | 635 | 596 | −6% | −28% |
| scriptw | 1 | 1025 | 924 | 873 | −5% | −15% |
| `goosew` itself | 4 | 387 | 423 | 357 | −16% | −8% |
| `goosew` itself | 2 | 482 | 484 | 451 | −7% | −6% |
| `goosew` itself | 1 | 682 | 887 | 754 | −15% | +11% |

`goosew` is the source tree that the [README](../../../../README.md#benchmarks) uses. With one job it takes longer than with `v2026.6-18`, mostly because of the clean-up pass that made the output 10% smaller in `v2026.6-25`.

### What still runs on one thread

A model of the self-build, made from the processor time of every step in a build without a profile, says what more cores would give: 771 ms with one core, 320 with four, 265 with eight and about the same with sixteen. Type checking takes about 130 ms of that on one thread, and the lifetime checks and the back end wait for it. Everything else has at least one step on several threads: parsing 28 ms with eight cores, optimizing 24 ms, code generation 65 ms.

A compiler that is built once from the seed of `v2026.6-29` runs the new steps on one thread, because the C code generator knows the thread hooks by name. Compile it once more with itself before measuring. The seed of this release knows them.

GitHub's Linux x64 machines have four virtual processors on two cores, and four jobs gain at most about 2.5 times there.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime, WABT and the published `wtime-aot`.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Conformance, native in three units | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Unit tests | 412 run, 11 skipped, none failed |
| Backend tests | 153 run, 4 skipped, none failed |
| Same bytes with 1, 2, 3, 4 and 8 jobs | scriptw, goose-surf's host and browser, `goosew` |
| Same bytes on several threads in small programs | 7,002 compiles of 5,396 test files, none differ |
| Random programs against upstream's checker | about 95,000 accepted programs, no missed lifetime error |

For the second to last row, a build with low thresholds uses the threads in programs of any size. The last two rows ran before PR 100, which only adds an option, and before the step limit.

All rows ran before PR 102, which only changes `--wasm-debug-map`. With it, 21,584 compiles of 5,396 programs (`-O0` and `-O2` Wasm, Wasm64 and C) give the same output as before, apart from the compiler's own path in C, and the tests of debug maps, job counts and shrinking calls pass.
