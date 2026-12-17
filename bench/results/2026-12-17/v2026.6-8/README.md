# Snapshot 97 workload refresh · December 17, 2026

The [low-contention release comparison](../snapshot-97/README.md) measures the speedup against upstream Goose. On Ryzen, the Snapshot 97 source build took **274.86 ms** compared with 253.04 s for upstream. The [Linux download on EPYC](../snapshot-97/README.md#published-linux-builds) took **460.33 ms** compared with 516.66 s for upstream on that guest.

These additional runs used the same Ryzen 7 7800X3D under **heavy and changing load**, with 16 logical CPUs available. The [tool hashes](pins.json) identify local Clang 23.1.5 profile-guided builds of v2026.6-7 (`before`) and v2026.6-8 (`after`). Times below are medians. Different suites experienced different load, including concurrent Rust builds during the Clang tests and qualification during the portable tests.

## Building the compiler

We froze [the same aeb051c tree](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) for all compiler builds. The [first](front-first.json) and [second](front.json) runs each included a warmup and eight rounds per configuration with balanced target and release order. Each used `-O2 --wasm-memory64 --wasm-max-pages 4194304 --jobs auto`. Running the results through Wasmtime or directly on x64 reproduced the same reference module (`27b5d24d…`) with one job.

| Output | Snapshot | Time | Range | Other busy CPUs | User instructions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 | 96 | 706.05 ms | 552–1,116 ms | 14.37 | 4.565 B |
| Direct Wasm64 | 97 | 621.78 ms | 493–782 ms | 14.21 | 4.565 B |
| wtime-aot x64 | 96 | 1,783.34 ms | 1,160–2,697 ms | 12.80 | 34.426 B |
| wtime-aot x64 | 97 | 1,988.15 ms | 1,334–3,034 ms | 13.16 | 34.423 B |

The [Clang runs](selfbuild.json) used three builds per level and cache state. Snapshot 97 with the runtime cached took 2.61 s at `-O0` and 13.67 s at `-O2`. Unchanged builds took 0.63 s and 0.92 s respectively. All twelve executables reproduced the reference module.

The old **758×** label divided a separate 260.51 s upstream build by the [Snapshot 95](../v2026.6-6/README.md#building-the-compiler) result under load. The raw files retain that historical upstream reference. The refreshed chart shows absolute times to avoid mixing load conditions.

## Checking large inputs

Ten processes per version and case alternated order after checking identical diagnostics. The import graph used four jobs. All other checks used one. See the [samples and input hashes](checks.json).

| Input | Snapshot 96, ms | Snapshot 97, ms | 96, million instructions | 97, million instructions |
| --- | ---: | ---: | ---: | ---: |
| 2,000 warnings after 256 KiB of padding | 3.08 | 3.53 | 24.30 | 24.33 |
| 1,024 match arms | 2.50 | 2.67 | 19.28 | 19.31 |
| 256 fields in reverse order | 1.80 | 1.98 | 8.37 | 8.40 |
| 769 files with repeated imports | 22.53 | 22.66 | 105.34 | 105.38 |

## Eight example programs

The [interleaved comparison](interleaved.json) rotated eight programs across six rounds at `-O2`. The median of the program medians was 7.00 ms for Wasm, 17.22 ms for wtime-aot x64, 203.60 ms for Snapshot 97 and Clang, and 122.76 ms for upstream Goose v2026.6 and Clang. The two Clang drivers reused the runtime. Both snapshots emitted byte-identical Wasm on all eight programs, totaling 215,910 bytes. The harness compared output against each fixture.

The [separate cache suite](cache.json) ran as the one-minute load average rose from 18 to 42. The Snapshot 97 Clang driver took 697.29 ms with an empty cache, 361.42 ms with only the runtime cached and 68.16 ms for an unchanged rebuild including linking. See [charts by program and cache state](../../../RESULTS.md#example-builds).

## Portable compiler

The [portable experiment](portable.json) rotated seven modes on the same frozen sources. Round zero populated the machine-code cache. The table uses rounds one through six. All 49 fresh processes wrote the identical Wasm64 module (`5534513c…`). Each mode saw a median of 13.8–15.2 other busy logical CPUs. These numbers characterize that loaded run. Compare with [earlier portable measurements](../../2026-12-14/v2026.6-4/README.md) only after accounting for the different modules and load.

| Compiler | Median wall time | Median engine compilation |
| --- | ---: | ---: |
| Native, one job | 1.034 s | — |
| Native, four jobs | 0.776 s | — |
| Native, automatic | 0.859 s | — |
| wtime-aot FastCompile | 3.614 s | 714 ms |
| wtime-aot | 2.244 s | 830 ms |
| wtime-aot with cached machine code | 1.579 s | 33 ms |
| Node 26.15.0 / V8 | 2.485 s | — |

The optional [parallel compiler](../../../../selfhost/wasm-jobs/README.md) used `--pipeline --bundled-host --worker-arrays --slim`, plus `--v8` for Node. Both hosts allowed eight threads with automatic job selection. The wtime-aot input was 6,464,865 bytes. The timing JSON records engine compilation separately within the end-to-end times.

### Excluded configurations

* The release Wasm64 download (`12a2de31…`, 65,536 pages) exhausted a data region at line 389 while compiling this full input with one job on both Node and wtime-aot. Node also failed with automatic jobs.
* Adding `--outline` to the optional configuration produced a module that failed validation. WABT reported an i64 value assigned to an i32 local at offset `0x44f6ed` (`5b0b77d1…`). The V8 variant (`7707f39f…`) failed at function 2631. Removing only `--slim` still failed (`45b865a9…`). Dropping `--outline` restored validation and matching output. This remains an open issue in the optional build.
* Node 24.19.0 lacked the required JSPI constructor for the parallel guest. The V8 measurements used Node 26.15.0.

## Compiler profile

Nine [instrumented builds](profile.json) collected 7,381 CPU samples. The median compiler interval was 488.05 ms with 13.26 other logical CPUs busy at the median. Lifetime analysis finished last in every run. The two leading functions, [life_eval](../../../../selfhost/checker_lifetimes.goose#L12060) and [life_eval_void](../../../../selfhost/checker_lifetimes.goose#L11862), received 616 of 2,585 lifetime samples (23.8%). The most sampled type-checking function was [check_expression](../../../../selfhost/checker.goose#L9062) with 309 of 877 samples.

In the representative trace, lifetime analysis took 329.10 ms, including 287.23 ms of main-thread CPU time. The main thread finished 111.22 ms after the worker. Even halving lifetime time would save at most 111.22 ms with other durations fixed. Halving emission alone would save zero in that trace. These are estimates for this trace. The 21.82 ms gap to the 1,000× Ryzen budget comes from the separate low-contention run.

* **First experiment** — Count how often the two evaluators repeat the same node classification in discovery and validation. Test a compact precomputed classification for those repeated branches. This is a local change but adds a lookup. If it removes 20% of the work in the two functions, their sample share suggests about 4.8% less lifetime CPU, or roughly 14 ms in this loaded trace. Verify with a logical fingerprint and fresh pairs.
* **Larger experiment** — Record a reusable traversal plan for immutable syntax and replay it over the two sets of changing lifetime state. This could remove more repeated dispatch across functions. A 10% reduction in lifetime wall time would save about 33 ms in this trace. It would take a larger rewrite, increase memory traffic and require checking evaluation order and invalidation. Neither projection establishes a low-contention win.

[Six ungated pairs](quick/bench.json) recorded nearly identical instruction counts and a median 58.8% reduction in minor faults with Snapshot 97. The [first gated attempt](low/bench.json) skipped all 500 preflight windows during qualification. A [second attempt](quiet/bench.json) after qualification skipped 172 more windows. Neither run produced a speed estimate.

The project qualification run passed 281 unit tests and 54 native checks. Both conformance suites reported only their known gaps. All 10,730 output comparisons matched. Four additional [profiler tests](../../../test_compile_lab.py) cover overlapping work, clock validation and paired reductions.

## Reproduction

Use an isolated full checkout with the [pinned tools](pins.json). The harness writes JSON into this directory. The refresh used Python 3.14.10, Wasmtime 50.0.1, Node 24.19.0 for examples, and wtime revision `d318013ea4863676addffbe58f77108d2a53c314` with Rust 1.99.1. The [refresh script](refresh.py) reuses the [previous workloads](../v2026.6-6/measure_release.py). The [portable script](portable.py) stages its compiler inputs separately.

```sh
dir=bench/results/2026-12-17/v2026.6-8
mkdir -p build
python3 -B "$dir/refresh.py" "$S96" "$S97" "$UPSTREAM_DIR" "$WTIME_AOT_CLI" \
  "$WTIME_AOT_LIBRARY" checks clang examples frozen
python3 -B "$dir/portable.py" "$S97" "$GOOSE_WTIME_AOT" "$NODE26"
python3 bench/compile_lab.py profile --compiler "$S97" --rounds 9 \
  --goal-ms 253.043 --out build/profile
python3 bench/compile_lab.py bench --compiler "$S96" --candidate "$S97" \
  --quick --rounds 6 --out build/counts
```

See the [profiling guide](../../../COMPILE_LAB.md) for phase definitions and the low-contention gate.
