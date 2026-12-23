# Pooled stacks in one memory, and less dead code

**December 23, 2026.** This change makes direct Wasm smaller and faster by default:

- Pooled data stacks live in one Wasm memory, so a load or store is one plain instruction. `--portable` keeps the pool of separate memories.
- At `-O1` and `-O2` the compiler drops functions and static tables that nothing uses once calls are inlined.
- Loops that copy one array to another by index, or fill one with a repeated byte, use `memory.copy` and `memory.fill` when bounds and overlap allow. `resize` with a wider value doubles an initialized run.
- Small programs no longer start optimizer threads.

## The examples

[measure.py](measure.py) compiled each example at `-O2` with both compilers, then ran the result ahead of time (`wtime-aot` v0.18.39) and in Node 24.22.1. Every pair printed the same output. Sizes are bytes and times are median milliseconds, including process start, from 21 alternating runs (7 for V8). [Raw samples](examples.json)

| Example | Wasm bytes | AOT executable bytes | Compile | AOT run | V8 run |
| --- | --- | --- | --- | --- | --- |
| errors | 39,645 → 17,372 | 103,111 → 53,087 | 11.92 → 12.10 | 0.92 → 0.94 | 64.42 → 69.72 |
| functions | 97,018 → 34,672 | 205,350 → 86,744 | 23.17 → 14.90 | 1.02 → 0.96 | 68.54 → 75.95 |
| life | 28,631 → 10,616 | 74,131 → 40,867 | 9.78 → 8.92 | 27.00 → 8.65 | 139.43 → 90.12 |
| maze | 44,781 → 12,178 | 103,100 → 40,196 | 12.12 → 10.97 | 1.06 → 1.01 | 71.13 → 65.65 |
| sieve | 20,555 → 5,977 | 57,749 → 30,399 | 9.85 → 8.62 | 1.88 → 1.38 | 64.44 → 62.55 |
| sorting | 100,470 → 33,841 | 217,589 → 78,651 | 21.00 → 14.40 | 205.92 → 98.10 | 533.41 → 554.51 |
| squares | 712 → 637 | 21,425 → 21,425 | 6.37 → 5.03 | 0.86 → 0.77 | 60.53 → 55.58 |
| sudoku | 23,594 → 6,591 | 57,851 → 31,710 | 9.76 → 8.82 | 11.48 → 11.88 | 66.31 → 66.10 |
| tour | 24,219 → 18,682 | 75,359 → 52,504 | 10.88 → 10.03 | 1.07 → 1.00 | 77.94 → 76.93 |
| vm | 32,512 → 13,734 | 78,268 → 40,702 | 9.75 → 8.58 | 0.99 → 0.94 | 76.57 → 65.31 |

By geometric mean, Wasm is **2.45×** smaller, AOT executables are **1.88×** smaller and compiles take **1.18×** less time. Runs of about a millisecond mostly measure process start. Of the three examples that run longer ahead of time, `life` is 3.1× faster, `sorting` 2.1× faster and `sudoku` unchanged. V8 compiles away most of the old bank dispatch, so it gains less.

[copy_fill.goose](copy_fill.goose) copies a megabyte 2,000 times and fills 200 float arrays. Ahead of time it went from 2,695–4,390 ms to 138–146 ms over three runs.

## A large program

Compile time for the frozen `aeb051c4` compiler (82,100 lines, Wasm64, `-O2`) didn't measurably change. Eight alternating builds had medians of 568 ms before and 607 ms after, with overlapping ranges of 514–670 ms and 584–633 ms. In 16 more pairs, the backend's median rose from 174 to 186 ms while its fastest run fell from 166 to 150 ms. Type checking, which this change doesn't touch, moved by 27 ms in the same runs. The module went from 8,600,854 to 8,316,645 bytes. Most of its functions are in use, so there is little to drop.

The goose-surf page engine went from 7,737,494 to 7,514,354 bytes. With `--wasm-outline`, v2026.6-18 wrote an invalid module for it. That now validates, at 6,789,816 bytes.

## Fixed along the way

- `--wasm-outline` byte comparisons ignored the caller's line parameter, which gave an invalid module.
- With separate memories, a host that called `goose.reserve` twice in one import lost every chunk but the last. `wtime-aot` programs that read more than 4,096 bytes of input were affected.

## Method and limits

The machine was a shared four-vCPU Xeon at 2.80 GHz. Both compilers were unprofiled development builds with Clang 18, built the same way: the old one from `f76338f`, the new one from this change. Release builds use a Clang 23 profile, so don't compare these compile times with release records. `examples.json` has the hashes.

One memory has to reach the last stack in use, so its reported size grows even though the gaps stay untouched. We didn't test engines that copy memory to grow it, or phones.

## Tried and left out

The native compiler reserves about 210 data stacks for a small compile, at three system calls each. A test program that reserved them in batches of 32 saved about a quarter of that time on most runs and nothing on one. We left the shared runtime alone.
