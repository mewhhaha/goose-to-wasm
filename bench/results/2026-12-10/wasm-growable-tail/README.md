# Single-memory growable tail on V8 and wtime

Under a 16 MiB guest budget, a profile trained with 1 MiB in array A let A grow to 12 MiB on V8, interpreted wtime and wtime-aot. Only the growable tail completed that input. When B grew from 64 KiB to 2 MiB, only equal fixed partitions completed it. A reference and slices taken before growth remained valid on every successful run.

The [second iteration](iteration-2/README.md) compares this first implementation with a planner that combines training runs and sizes secondary regions together.

## Capacity under the same budget

Each cell gives the grown linear memory in MiB on V8. The interpreter and AOT runners had the same pass or trap outcome in every cell. Each guest has one memory. The two holdouts are runtime inputs to the same compiled module per layout. Sizes below describe appended data, in addition to three initial bytes in each array.

| Input | Equal fixed | Profile on main | Smaller floor, PR #16 | Growable tail |
| --- | ---: | ---: | ---: | ---: |
| Training size, A 1 MiB and B 64 KiB | 16 | 16 | 16 | 4.38 |
| A grows to 8 MiB | trap | trap | 16 | 11.38 |
| A grows to 12 MiB | trap | trap | trap | 15.38 |
| B grows to 2 MiB | 16 | trap | trap | trap |
| B grows to 8 MiB | trap | trap | trap | trap |
| Previous live-alias workload, half-size training | trap | trap | 16 | 13.25 |

The four holdouts had the same results at both pointer widths. Across 480 executions, all 168 successes matched a separate 64 MiB fixed reference byte for byte. The other 312 reported region exhaustion. Grown linear memory measures the Wasm buffer size. Host RSS was not measured.

## Execution time

Median guest execution time in milliseconds across four runs per engine, with fresh instances and alternating layout order. Modules included region statistics in every arm. wtime used its default interpreter mode and wtime-aot used its default x64 optimizing backend.

| wasm32 input | Layout | V8 | wtime | wtime-aot |
| --- | --- | ---: | ---: | ---: |
| A grows to 8 MiB | Smaller floor | 0.61 | 3.57 | 2.06 |
| A grows to 8 MiB | Growable tail | 2.66 | 3.52 | 3.93 |
| A grows to 12 MiB | Growable tail | 4.01 | 5.16 | 6.36 |
| Previous live-alias workload | Smaller floor | 10.35 | 464.06 | 3.38 |
| Previous live-alias workload | Growable tail | 13.16 | 503.27 | 5.52 |

On the live-alias workload the tail saved 2.75 MiB and took longer on every engine. A separate six-run sensitivity check rounded growth up to 16-page boundaries in a post-linked wasm32 module. Median V8 time on the 8 MiB input moved from 2.64 to 2.38 ms and wtime stayed at 3.54 ms. Both wtime backends took longer on the live-alias case with that rewrite. The PR keeps exact-page growth.

## Self-hosted compiler

All four layouts used the same compiler sources from `9131042`, compiled to Wasm64 at `-O0`, with 949 regions and a 256 MiB budget. A separate 4 GiB fixed module trained on compiling `squares.goose`. Each mode then compiled three examples on each of the three target runners. Every successful compiler output matched the baseline native compiler byte for byte.

| Compiler input | Equal fixed | Profile on main | Smaller floor | Growable tail |
| --- | ---: | ---: | ---: | ---: |
| `squares.goose`, training input, V8 grown MiB | 190.44 | 223.38 | 191.31 | **4.88** |
| `sieve.goose`, new input | failed | failed | failed | failed |
| `sorting.goose`, new input | failed | failed | failed | failed |

The training run picked region 285, which peaked at 64 KiB. Independent roomy profiles showed that compiling the sieve used 436 KiB in previously unused region 594. Compiling sorting used 3 MiB in region 654, which had used 12 KiB in training. In the sorting tail run, both wtime hosts reported region exhaustion. V8 reported a source-read failure when the host could not fill the guest buffer. The source compiled successfully with the roomy reference.

A single tail is a useful opt-in when an array dominates across inputs. The smaller-floor policy is faster on the live-alias case when it fits. A second independently growable region would require emitter and host work for references that can point into either memory. Its potential benefit depends on how many regions grow together. The compiler holdouts exceeded several cold budgets.

## Verification and reproduction

The default configuration reached a bootstrap fixed point, passed 54 native checks and the unit suite (244 run, 12 skipped), and produced zero differences in 10,721 output comparisons. The opt-in layout ran 4,779 Direct Wasm contracts at each width with the recorded two wasm32 gaps and six memory64 gaps. The contract run gave every logical region a large equal training weight to exercise layout correctness. The holdouts above exercise capacity under observed profiles.

The Ryzen 7 7800X3D runs used CPU 7 and Node 26.13.1 (V8 14.6). Binary hashes, full engine versions, training profiles, module hashes, individual times and compiler diagnostics are in [results.json](results.json). Supply the compiler from the base revision, the [smaller-floor compiler](https://github.com/mewhhaha/goose-to-wasm/pull/16) at `28e0f78`, and the candidate. The script reads the [previous alias fixture](https://github.com/mewhhaha/goose-to-wasm/pull/15) from commit `39580ab` in the local Git object database.

```sh
mkdir -p build/frozen-main
git archive 9131042 selfhost native stdlib examples | tar -x -C build/frozen-main
taskset -c 7 python3 bench/results/2026-12-10/wasm-growable-tail/measure.py \
  --baseline /path/to/main/goosew --small-floor /path/to/pr16/goosew \
  --candidate /path/to/candidate/goosew --node /path/to/node \
  --wtime /path/to/goose-wtime --wtime-aot /path/to/goose-wtime-aot \
  --frozen-main build/frozen-main --output build/tail-measure
```
