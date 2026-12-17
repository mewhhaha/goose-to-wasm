# Array-shrink replay under low contention

**The combined prototype reduced median paired CPU time on all four runners. Elapsed time was inconclusive.** It finished sooner in 126 of 240 matched rounds. Each runner's interval for elapsed time included zero. The [earlier investigation](../shrink-replay/README.md) measured 3.61% fewer lifetime instructions and 0.79% fewer instructions across the build. Its two prototypes and these rebuilds have identical generated C but different training profiles.

## Prototypes

Each row shows medians in milliseconds and the median percentage saved relative to Snapshot 97 **within** matched rounds. Positive values mean less time. The proof column extends the existing shortcut to eligible global and multiple-owner effects. The combined compiler also remembers successful checks for disjoint local holders. The bracketed intervals cover the combined change in elapsed time.

| Four-vCPU guest | Baseline | Proof | Combined | Proof saved | Combined saved [95% interval] | Combined CPU saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Xeon 6975P-C](prototype-1.json) | 391.57 | 392.52 | 391.81 | −0.08% | +0.03% [−0.42, +0.36] | 0.52% |
| [Xeon Platinum 8573C](prototype-2.json) | 599.91 | 597.70 | 598.77 | +0.15% | +0.08% [−0.23, +0.50] | 0.42% |
| [EPYC 9V45](prototype-3.json) | 349.67 | 345.76 | 344.70 | +0.26% | +1.17% [−1.35, +2.40] | 0.30% |
| [EPYC 9V74](prototype-4.json) | 372.20 | 373.31 | 373.17 | −0.04% | −0.20% [−0.61, +0.30] | 0.42% |

The holder cache alone saved 0.18–0.61% paired CPU time compared with the proof extension. It adds 64 entries on first use and falls back to the ordered walk on a possible alias. We retained both changes for the reduced work. The larger option is to skip groups of effects. The [earlier trace](../shrink-replay/README.md#recommendation) found matching signatures and sampled state for only 8.4% of nonempty plain effects. Testing that approach requires tracking invalidation across whole calls and preserving the first diagnostic. Its cost and time savings remain unknown.

## Snapshot 98 source build

The [second run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50115351443) compared the verified [Snapshot 98](../../../../selfhost/results/2026-12-17/snapshot-98/README.md) executable with the same Snapshot 97 baseline. Each of four new Xeon 6975P-C guests ran 40 blocks with both orders. All 320 pairs passed the same load and digest checks. Snapshot 98 finished sooner in 167 pairs. These local Clang builds used the frozen profiles. The Linux download trains a separate profile during packaging.

| Guest | Snapshot 97 (ms) | Snapshot 98 (ms) | Paired time saved [95% interval] | CPU saved | Faster |
| --- | ---: | ---: | ---: | ---: | ---: |
| [1](release-1.json) | 403.481 | 403.300 | −0.10% [−0.82, +0.57] | 0.33% | 39/80 |
| [2](release-2.json) | 404.862 | 405.293 | −0.03% [−0.46, +0.22] | 0.21% | 39/80 |
| [3](release-3.json) | 382.962 | 382.978 | +0.15% [−0.04, +0.51] | 0.56% | 46/80 |
| [4](release-4.json) | 407.809 | 407.956 | +0.13% [−0.49, +0.84] | 0.33% | 43/80 |

On Ryzen, [12 alternating instruction pairs](instructions.json) fell from a median of 4.565 billion to 4.529 billion instructions. The median paired reduction was **0.79%** and the range was 0.78–0.80%. These counts include busy runs. Use the [instruction runner](../atomic-training/compare_profiles.py) with the old and new compilers, the previous profile, a fresh JSON path and `--instructions-only --pairs 12`. Its historical labels `before` and `atomic` identify Snapshot 97 and 98 respectively. Both used atomic profile counters. The [timing workflow](release.yml) records the release comparison commands.

## Method

The [local attempt](local.json) admitted no rounds on the Ryzen 7 7800X3D in 120 seconds with a two-CPU background limit. The [hosted comparison](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50113460982) used four Ubuntu 24.04 guests. Each had a limit of 0.5 other busy logical CPUs. [The runner](../compiler-pages/pairs.py) checked a 350 ms window before each round and retried the whole round if any build exceeded that limit. All 240 timed triplets passed. Each guest ran ten randomized blocks containing all six orders after one warm-up per compiler.

The input was [aeb051c](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) with the daemon disabled, Direct Wasm64, automatic jobs, `-O2` and 4,194,304 maximum pages. Each build had to reproduce Wasm SHA-256 `5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f`. CPU time sums user and system time across compiler threads. This study compares compiler builds. It has no new upstream reference.

To reproduce the prototypes, start at [38e5f3e](https://github.com/mewhhaha/goose-to-wasm/tree/38e5f3ec5600ca7f1a4e258f909ff3e8467a8495). Use the [previous recipe](../shrink-replay/details.md#reproduce) with Clang 23.1.5. Compare seed, profile and executable hashes against [proof](version-build.log) and [combined](work-build.log). Run the [workflow commands](hosted.yml) with the corresponding binaries. Run `python3 summary.py` in this directory to check the tables. The [summary script](summary.py) takes 10,000 bootstrap samples of complete balanced blocks within each guest. The intervals describe these runs only. They do not account for different profile training runs, processors or host scheduling across guests.
