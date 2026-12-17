# Direct Wasm64 under low contention · December 17, 2026

Snapshot 95 rebuilt the frozen compiler in **299.9 ms** across 8 matched rounds. The published release run took 343.8 ms with 6.7 other logical CPUs busy. The original 269.3 ms result used Snapshot 93 on a nearly idle machine. In this comparison Snapshot 93 took **291.8 ms** under the same load rule as Snapshot 95.

![Direct Wasm64 builds across three releases](../../../charts/direct_baseline.svg)

## Timing baseline

| Release | Median, ms | Range, ms | Other CPUs busy | Instructions, billions | vs. upstream |
| --- | ---: | ---: | ---: | ---: | ---: |
| v2026.6-4 (Snapshot 93) | 291.8 | 270.0–297.6 | 1.17 | 4.686 | 893× |
| v2026.6-5 (Snapshot 94) | 294.6 | 273.0–314.9 | 1.10 | 4.711 | 884× |
| v2026.6-6 (Snapshot 95) | 299.9 | 281.5–339.4 | 1.20 | 4.875 | 869× |

The final column divides a [separate upstream Goose v2026.6 and Clang build](../../2026-12-13/body-checks/front.json) of **260.51 s** by each median. That build used the same sources, a cached runtime and 1.8 other logical CPUs. These ratios describe compiler build time only.

We ran the locally built, Clang 23.1.5 profiled compilers matching the archived SHA-256 digests on a Ryzen 7 7800X3D under Linux. All 16 logical CPUs were available. Each process compiled [`aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) with its standard library and native headers at `-O2 --wasm-memory64 --wasm-max-pages 4194304 --jobs auto`. The daemon was off. We removed the output before timing and checked the module against its release-specific digest afterward.

A round includes one fresh build per version after one warmup each. It qualifies only if **all three** average at most **2.00 other busy logical CPUs**. We subtract child user and system CPU time from system-wide busy time and divide by elapsed time. The runner records that estimate to two decimal places. Elapsed time itself never determines which samples pass.

The [paired measurements](baseline.json) include the initial 24 rounds under ordinary load and 12 more started after a 350 ms preflight below three busy CPUs. We applied the two-CPU limit retrospectively to **every** round. It retained eight of the twelve lighter rounds and none of the first 24. Five of the six possible launch orders are represented. The earlier **295.1 ms** Snapshot 95 figure includes all twelve lighter rounds.

The stricter [runner](baseline.py) now checks the same two-CPU limit before and during each round. It targets twelve passing rounds, twice through all six launch orders, retrying rejected orders. During the [first fresh collection](busy.json), the only round that started exceeded the limit. No preflight passed in the second window. The two attempts ran for 10 minutes and 6½ minutes respectively. The eight earlier qualifying rounds form the baseline until a complete balanced run is available.

The difference between Snapshot 94 and 95 medians is **+1.8%**. Snapshot 95 took longer in 6 of 8 matched rounds. The ranges overlap, so use the paired data and instruction counts alongside wall time. Compare future releases with the same input, flags, hardware and load rule.

## Where the extra instructions came from

The largest change was in the profile Clang used to build the compiler. With the archived release profiles, Snapshot 95 retired **164 million more user-mode instructions** than Snapshot 94 on this workload. With both profiles disabled the difference fell to **2 million**, though both compilers then did more work. This comparison includes interactions between the compiler source, profile and Clang optimizations.

### Find the first divergence

The [instruction measurements](instructions.json) are medians of three fresh processes per configuration. Each column counts the entire command through the indicated stopping point. The columns overlap. The full compile ran with `--jobs auto` in every row, including those trained with one job. Values are millions of user-mode instructions across the process and its workers.

| Clang build | Snapshot | Parse | Check | Direct Wasm64 |
| --- | ---: | ---: | ---: | ---: |
| Release profile | 94 | 572.55 | 2,211.44 | 4,710.77 |
| Release profile | 95 | 628.83 | 2,313.80 | 4,874.59 |
| No profile | 94 | 639.67 | 2,455.32 | 5,118.04 |
| No profile | 95 | 638.26 | 2,454.88 | 5,120.23 |
| One training job | 94 | 606.13 | 2,218.09 | 4,660.65 |
| One training job | 95 | 602.83 | 2,214.46 | 4,675.43 |
| Parallel training, atomic counters | 94 | 570.81 | 2,187.76 | 4,571.74 |
| Parallel training, atomic counters | 95 | 570.85 | 2,183.81 | 4,565.05 |

Parsing already accounts for 56 million extra instructions. The gap reaches 102 million by the end of checking. Even when the measured compile uses one job, the release gap persists at 130 million instructions, falling from 4,494 million to 4,250 million for Snapshot 95 with atomic training. The [driver probe](diagnose.py) checks the expected module hash on every full build.

### Check the training counters

The [release trainer](../../../../scripts/train_bootstrap_profile.py) runs instrumented C on multiple workers. Clang 23.1.5 emitted ordinary `incq` updates to shared profile counters. Two workers can overwrite each other’s increments. With `-fprofile-update=atomic` on the instrumented build, the same updates use `lock incq`. Only the trainer needs this flag.

The [counter probe](counters.py) repeats the existing memory64 training workload three times per configuration on Snapshot 95. It checks the generated bytes and reads two adjacent counters from `lex_tokens` in the instrumented seed. The two controlled runs agree on the loop counts. The default profile can even report more visits to the second block than to the first.

| Counter updates | Block 6 over three trials | Block 7 over three trials |
| --- | --- | --- |
| Parallel, default | 1,283,256 • 1,335,483 • 1,326,374 | 1,284,608 • 1,336,268 • 1,327,248 |
| Serial | 1,383,591 each | 1,383,524 each |
| Parallel, atomic | 1,383,591 each | 1,383,524 each |

All nine runs emitted [identical Wasm](counters.json). Parallel work assignment can still vary, so the complete atomic profiles had different hashes. The serial profiles matched byte for byte.

In the full weighted training mix, Snapshot 95’s archived profile recorded 3,770,403 visits to lexer block 6. The serial and atomic controls both recorded 5,642,812. Snapshot 94’s corresponding values were 4,950,758 and 5,613,552. The loss is visible in both releases and larger in the Snapshot 95 profile. The lexer illustrates the problem across the training process. Its counter alone cannot explain a specific share of the total instruction difference.

### Implications for future releases

- **Small change.** Enable atomic updates when compiling the trainer and regenerate the profile. In this experiment Snapshot 95 used **6.35% fewer instructions** than its release build, with the same Wasm output. This adds contention during training. A release change would need qualification on other targets and workloads. The instruction reduction does not guarantee an equal elapsed-time gain.
- **Longer-term option.** Keep separate counters per worker and merge them at the end of training. This would require compiler runtime integration, extra storage and validation of worker shutdown and profile merging. It could preserve parallel coverage with less contention during training. That benefit is unmeasured.

These diagnostic builds left the release unchanged. The machine was too busy for a matched elapsed-time comparison of the training methods. The [follow-up comparison](../atomic-training/README.md) measures the refreshed profile on the same seed using two hosted runners.

## Reproduction

Use a full Git checkout with the release tags and frozen source history. The runs used Linux x86-64, Python 3.14.10, Clang and llvm-profdata 23.1.5, 16 logical CPUs and permission to count user-mode instructions. The [build helper](prepare.sh) extracts the tagged seeds and builds each with its own archived profile. Omit `--controls` to prepare just the three baseline compilers. Use a fresh output directory.

```sh
D=bench/results/2026-12-17/direct-wasm64
mkdir -p build
work="$PWD/build/direct-compare"
bash "$D/prepare.sh" "$work" --controls
python3 "$D/diagnose.py" "$work" "$work/instructions.json"
python3 "$D/counters.py" "$work/6" "$work/counters.json"
python3 "$D/baseline.py" "$work/4/goosew" "$work/5/goosew" "$work/6/goosew" \
  --output "$work/baseline.json"
```

[Baseline runner](baseline.py) · [Hardware counter and background load calculation](../../2026-12-16/throughput/compare.py) · [Archived release measurements](../v2026.6-6/README.md) · [Original quiet reference](../../2026-12-14/v2026.6-4/README.md)

To inspect the archived lexer counts use `llvm-profdata show --counts --function=g_fn36502 "$work/6/profile.profdata"`. The Snapshot 94 symbol is `g_fn34525`. Block numbers start at zero in the printed block array. For the controls substitute `training/bootstrap/profile.profdata` or `atomic-training/bootstrap/profile.profdata` under the same directory.
