# A clean-up pass over finished Wasm bodies

`-O2` Wasm is about 10% smaller. The emitter writes each expression on its own, so many values passed through a local that was read once, copied or never read. `selfhost/tidy.goose` now goes over each finished function body.

| Program | Main at 1e06526 | With the pass |
|---|---:|---:|
| `errors` | 16,779 | 15,065 |
| `functions` | 29,990 | 27,107 |
| `life` | 9,752 | 8,914 |
| `maze` | 11,119 | 10,190 |
| `sieve` | 5,552 | 5,096 |
| `sorting` | 29,127 | 26,371 |
| `squares` | 621 | 589 |
| `sudoku` | 5,593 | 5,245 |
| `tour` | 17,794 | 15,995 |
| `vm` | 12,998 | 11,385 |
| Drawing and H.264 | 72,169 | 65,690 |
| `goosew` itself, Wasm64 | 8,900,940 | 8,283,809 |

`wasm-opt -O1` still removes 8% from the ten examples, down from 15%, and `-Os` 19%, down from 26%.

## What the pass does

1. It splits each local into its separate values: a set and the reads that only see that set.
2. A walk forward moves a value to its only read, where nothing in between changes what it depends on. Reads of a copy or a short constant use the original. Traps, calls, loads and stores keep their order.
3. A walk backward drops sets that nothing reads, with their expressions if those only compute.
4. What is left gets new local numbers, grouped by type. Values that are never needed at the same time share a local.

A body with an instruction that the pass doesn't know stays as it was. The hand-written runtime functions don't go through it yet.

## Compile time

The pass is new work, so three other changes pay for it:

- `selfhost/compiler_regions.c` takes regions from batches of 16. A small compile needs about 200 regions, and each now takes one system call instead of three to five.
- With several jobs, emission gets about two thirds of the threads. The checks beside it need half as long.
- Large programs are split into four pieces a thread instead of two.

Milliseconds at `-O2` on a shared four-core cloud machine, lower quartile of 200 alternating runs, and medians of 14 and 7 for the compiler itself. Both compilers were built like a release, with a profile and as one unit. The new one was built before the last fixes to the pass, which change few instructions.

| Program | Before | After |
|---|---:|---:|
| `squares` | 3.96 | 3.57 |
| `functions` | 11.86 | 12.12 |
| `vm` | 6.30 | 6.23 |
| `tour` | 6.90 | 6.84 |
| `goosew` itself | 575 | 582 |
| `goosew` itself, `--jobs 1` | 1,119 | 1,259 |

The published `v2026.6-24` build made the last two rows look too good here. Against it, this version took 4 to 10% longer with four jobs and 20 to 30% with one. The release therefore lists the new code with less work and gives emission a thread for every job. [Its measurements](../snapshot-114/README.md#comparison-with-the-published-v20266-24-linux-build)

## Speed of the output

With `wtime-aot` from main at 0790fcd4, in millions of instructions:

| Program | Before | After |
|---|---:|---:|
| 20 frames of drawing and H.264 | 402.5 | 396.6 |
| goose-crypto, each primitive once | 80.2 | 81.0 |
| LangArena `fannkuch` | 1,057.9 | 1,094.3 |
| LangArena `hash_sha256` | 773.0 | 680.0 |
| LangArena `sort_merge` | 796.8 | 796.3 |
| LangArena `hash_crc32`, `mandelbrot`, `sieve`, `sort_quick` | | unchanged |

**Use `wtime-aot` v0.18.52 or later.** Older versions don't split the array views in the shorter code. With v0.18.51 the encoder takes about 1.4 times as long as before when it is built as Wasm64 with sparse stacks. Wasm32 builds keep their speed.

In V8 (Node 24) the drawing loop takes 1.91 instead of 2.12 ms a frame. Encoding and 22 measurements of goose-crypto differ by 5% or less in both directions.

## Tests

`tests/tidy_fuzz.py` makes random modules that leave several values waiting on the stack, and compares results, traps, calls, globals and memory in Node before and after the pass. It found most of the mistakes in earlier versions, the last ones at a rate of 1 in 2,000 modules. The version in #85 agrees on 19,500 modules, and the one in `v2026.6-25` on 7,800 others. `tests/test_wasm_tidy.py` runs 1,000 of them.
