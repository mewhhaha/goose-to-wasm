# Atomic training counters · December 17, 2026

With the refreshed Clang profile, the Direct Wasm64 self-build took **3.31% less time on AMD** and **2.51% less on Intel** with automatic parallelism. It finished sooner in 52 of 60 low-contention pairs. The one-job control improved on both machines too. The published v2026.6-6 archives are unchanged.

| Runner and raw samples | Jobs | Original, ms | Atomic, ms | Paired time saved | Median interval | Wins |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [1 · AMD EPYC 9V45](runner-1-auto.json) | auto | 485.5 | 466.1 | 3.31% | 2.60–5.01% | 26/30 |
| [2 · Intel Xeon 6975P-C](runner-2-auto.json) | auto | 518.4 | 504.2 | 2.51% | 2.37–2.95% | 26/30 |
| [1 · AMD EPYC 9V45](runner-1-1.json) | 1 | 716.5 | 700.3 | 2.29% | 1.40–2.59% | 26/30 |
| [2 · Intel Xeon 6975P-C](runner-2-1.json) | 1 | 799.4 | 775.5 | 3.32% | 2.94–3.80% | 29/30 |

![Median Direct Wasm64 self-build times by training profile](../../../charts/atomic_training.svg)

The table and chart show the median time per executable. Time saved is the median of `100 × (1 − atomic / original)` within individual pairs. The interval spans the 10th to 21st ordered savings out of 30, a distribution-free 95.7% interval for the median if pairs are independent. Shared host conditions can correlate successive pairs. Read each runner separately.

## Measurement

Each GitHub Actions VM ran the same two Linux executables built from the Snapshot 95 seed. We changed only the profile Clang consumed, from [v2026.6-6](https://github.com/mewhhaha/goose-to-wasm/tree/0d350817577bf91a362ac596d408879f2908c565) to the refreshed profile. Each invocation compiled [the frozen sources](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) with the bundled standard library at `-O2 --target wasm-direct --wasm-memory64 --wasm-max-pages 4194304`. The daemon was off. The [runner](compare_profiles.py) removed the output before timing each fresh process and verified the Wasm SHA-256 afterward. Every completed build produced `5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f`.

After one warmup per executable and job setting, each series alternated launch order, with 15 qualifying pairs per order. A 350 ms preflight required at most 0.50 other busy logical CPUs on each four-vCPU guest. Both builds had to meet the same limit. We subtracted child CPU time from system busy time including steal and divided by wall time, rounding the estimate to two decimals. The rule uses at most one eighth of available CPUs, capped at two. It never filters by elapsed time. The guest cannot detect all physical host contention.

All 120 attempted pairs qualified. The highest observed background load was 0.26 CPUs on AMD and 0.33 on Intel. With automatic parallelism, median time savings were positive in both launch orders on each runner. Counting all compiler threads, the median paired CPU time savings were 4.01% on AMD and 3.23% on Intel.

## What changed

Clang now compiles the [instrumented trainer](../../../../scripts/train_bootstrap_profile.py) with `-fprofile-update=atomic`. Parallel workers previously lost increments when they updated the same counters. In the full weighted profile, lexer block 6 of `g_fn36502` rose from 3,770,403 to 5,642,812 visits, matching the [serial control](../direct-wasm64/README.md#check-the-training-counters). The flag only affects training. The seed C, training inputs, weights and production compiler flags are unchanged.

The [local instruction measurements](local-instructions.json) cover six pairs on a Ryzen 7 7800X3D with 16 logical CPUs. Median retired user-mode instructions for `--jobs auto` dropped from **4.875 billion to 4.565 billion** (6.35%). A [fresh rebuild](instructions-repeat.json) reproduced both executable hashes and the 6.35% instruction reduction across six more pairs. Each pair saved more than the earlier 164 million instruction increase from Snapshot 94 to 95. Background work exceeded the two-CPU limit, so these runs contribute no wall times. The [299.9 ms Ryzen baseline](../direct-wasm64/README.md) still describes the original Snapshot 95 profile. The hosted runs have no matching upstream measurement.

Atomic increments can slow training when workers share counters. A longer-term alternative would keep counters per worker and merge them at shutdown. That could reduce training contention at the cost of more memory and changes to LLVM profile collection and worker shutdown. We have no measured gain for that approach.

## Reproduce

Use a full checkout at this change on Linux x86-64. The measured executables used Clang 23.1.5 on CachyOS. The [pair builder](build_pair.sh) checks the frozen C and both profiles, and fails on profile mismatches. The [first hosted build attempt](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50010201663) stopped when Ubuntu Clang 23.1.8 rejected three functions in the old profile. The [timing run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50010856759) used the exact local executables, verified by SHA-256. These binaries require x86-64-v4. A runner that failed to start the original binary during warmup supplied no measurements.

```sh
D=bench/results/2026-12-17/atomic-training
mkdir -p build
p=build/profile-pair
bash "$D/build_pair.sh" "$p"
for jobs in auto 1; do
  python3 "$D/compare_profiles.py" "$p/before" "$p/atomic" "$p/before.profdata" \
    "$p/$jobs.json" --jobs "$jobs" --pairs 30 --timeout 480
done
# Requires Linux perf_event_open access for inherited user-mode instructions.
python3 "$D/compare_profiles.py" "$p/before" "$p/atomic" "$p/before.profdata" \
  "$p/instructions.json" --instructions-only --pairs 6
```

To repeat training, use `python3 scripts/train_bootstrap_profile.py --cc clang-23 --profdata llvm-profdata --output build/retrain` with LLVM 23.1.5. Parallel scheduling can change profile bytes. Use the archived profiles to reproduce the comparison.

[Bootstrap verification](bootstrap.json) used the refreshed profile and reproduced the seed C byte for byte. [Qualification](qualification.json) passed all 280 unit tests and 54 native checks. All 10,730 output comparisons matched. The default and memory64 suites reported only their two and six known gaps, respectively.
