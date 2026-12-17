# Recursive lifetime rechecks in Direct Wasm64 self-builds

**Keep the current checker.** Both prototypes reduced instruction counts in all 12 whole builds. The worklist saved only another 0.033% over direct version checking, and neither prototype demonstrated an elapsed-time speedup. The [patches and reproduction steps](details.md) are available for further experiments.

## Measured results

The [version prototype](version.patch) checks whether a recursive call read the same summary and return value that the function eventually produced. The [worklist](work.patch) adds reverse dependencies to identify the callers affected by a change. Both ran against [Snapshot 97](../snapshot-97/base-boot.json) on the same Ryzen 7 7800X3D. Each candidate used its own atomic training profile.

| Compiler | Discovery body evaluations | Lifetime instructions | Whole-build instructions | Whole-build time under load | Faster builds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Snapshot 97 | 4,098 | 1,107.56 M | 4,565.58 M | 358.46 ms | — |
| Version tracking | 3,983 | 1,100.97 M | 4,559.18 M | 400.59 ms | 5/12 |
| Version tracking and worklist | 3,856 | 1,098.34 M | 4,557.67 M | 380.92 ms | 4/12 |

Instruction and time columns are separate medians. Paired changes below use the median change within each rotation, which can differ from comparing the column medians.

* [Lifetime analysis](lifetime.json) used **0.59% fewer instructions** with version tracking and **0.855% fewer** with the worklist. Version tracking reduced instructions in 12 of 12 comparisons and the worklist in 11 of 12.
* [Whole builds](ungated.json) used **0.14% fewer instructions** with version tracking and **0.17% fewer** with the worklist. The median savings were 6.41 M and 7.90 M instructions. Elapsed time increased by 8.27% and 6.06% in the paired measurements. Median background use was 8.08, 9.21 and 8.52 other logical CPUs respectively. Load varied too much to attribute those time differences to the checker.
* The [quiet comparison](quiet.json) admitted zero rounds. All 343 preflight windows over 120 seconds exceeded the limit of two other busy logical CPUs. There is no low-contention timing result for either prototype.

The [prior quiet baseline](../lifetime-profile/README.md#timing-and-controls) needed a 26.26 ms reduction from 279.30 ms to reach 1,000× against a separate upstream Goose run. Even applying the worklist's 0.855% lifetime instruction reduction proportionally to the entire 279.30 ms would suggest only about 2.4 ms. That is an optimistic illustration. Instructions, critical-path duration and elapsed time need separate measurements.

## Why the worklist saved little

Of the [1,283 repeat body evaluations](../lifetime-profile/README.md), version tracking avoided 115 and the worklist avoided 242 in total. The [queue trace](queue.txt) contains 235 group checks. Across 1,030 member visits, 536 initially needed rechecking. Following reader dependencies added 393, leaving only 101 outside the queue. In 203 groups every member needed a recheck. For example, on the second visit to the parser group starting at frame 70, eight initial frames caused all 29 members to be revisited.

The [correctness checks](details.md#correctness-evidence) preserved the 22 state-changing parser retries, final lifetime state and Wasm output. Both prototypes matched all 260 recursive fixture results. The worklist changed the last caller recorded during discovery. That difference disappeared after validation.

For a smaller follow-up, measure how much the first-read snapshots cost by counting the new reads and allocations on self-recursive calls only. Reducing this overhead is a local change, with limited upside given the 115 skips. A larger experiment would track which parts of each summary a caller consumes. Predict which of the 393 propagated rechecks could be avoided before changing traversal. Finer tracking needs more storage and must account for aliases, global effects and partial results. The measured savings here do not justify adding that complexity yet.
