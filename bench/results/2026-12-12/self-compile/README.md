# Full compiler rebuilds under low contention

[December 12 trials](repeat.json) · [Measurement script](repeat.py) · [Charts](../../../RESULTS.md#one-compiler-build)

We repeated the four standard configurations from the [December 11 run](../../2026-12-11/readme/README.md#one-full-build) on the same Linux Ryzen 7 7800X3D machine. The compiler, Wasm guest, engine, source tree and flags are unchanged. Only the scheduling and load measurements changed. The difference in elapsed time reflects benchmark conditions.

| Compiler | Median of eight trials | Range |
| --- | ---: | ---: |
| Native, one job | 0.770 s | 0.736–1.027 s |
| Native, eight jobs | 0.565 s | 0.548–0.583 s |
| Wasm64 on wtime-aot, cold | 2.045 s | 1.970–2.106 s |
| Wasm64 on wtime-aot, prepared | 1.675 s | 1.628–1.787 s |

Each run starts a new process, reads the full compiler source tree, checks it, optimizes it at `-O2` and emits Wasm64. We delete the preceding output and verify all 9,889,200 bytes against the native reference outside the timer. Only the prepared control reuses engine machine code. A separate untimed invocation primes that cache. All runs disable the daemon and use an unprofiled compiler without a build cache. Filesystem caches stay warm.

## Measuring contention

We rotate the four modes and reverse the order in adjacent rounds. Before each trial, the harness waits for a one-second interval with at most 3.5 of 16 logical CPUs busy on average and at most 3% CPU pressure. Linux CPU pressure measures the fraction of time one or more runnable tasks waited for CPU access.

During each invocation, the harness estimates background CPU use from the change in busy ticks in `/proc/stat` minus the CPU time charged to the benchmark child and its threads. It divides by elapsed time to get the average number of logical CPUs used by other work. The sample covers process launch through output verification. The timer for the reported build ends at process exit. The pressure reading during the build includes the benchmark's own parallel workers.

With these limits, the median background load across 32 accepted builds was **1.73 logical CPUs**. The highest was 3.27. One extra eight-job run used 3.66 background CPUs and took 0.657 s. The harness kept this trial under `excluded` and repeated it. Including it would give a median of 0.568 s across nine runs. No elapsed-time cutoff or outlier trimming was used. The one-minute system load recorded as `load` also reflects recent builds and earlier activity.

## Experimental workers

The [worker comparison](workers.json) uses the [same seven configurations](../../2026-12-11/private-mappings/README.md) as the earlier Linux experiment. Six rounds rotate and reverse the order. The same load limits apply to all 42 timed builds. All 42 completed trials met the limits. The harness stopped after trial 41. We verified the runner hashes and resumed with the final eight-worker mapping trial, keeping all earlier measurements. Speedup is the median of the six within-round ratios of serial to experimental build time.

| Configuration | Median time | Paired speedup | Wins out of six |
| --- | ---: | ---: | ---: |
| Standard serial runner | 1.971 s | 1.00× | — |
| Copy, four workers | 1.701 s | 1.16× | 6 |
| Map, four workers | 1.667 s | 1.18× | 6 |
| Map, eight workers | 1.595 s | 1.23× | 6 |
| Parallel checks, four workers | 1.645 s | 1.19× | 6 |
| Parallel checks, eight workers | 1.575 s | 1.27× | 6 |
| Lighter AOT, eight workers | 1.569 s | 1.25× | 6 |

We sampled peak proportional set size in five separate builds. These use the same pre-run idle check and the original 20 ms sampling interval. Each build, including the memory samples, must match the same verified Wasm64 reference.

## Examples and runtime

The [eight example builds and six runtime workloads](examples.json) ran separately at checkout `9942497` with the [existing five-round harness](../../2026-12-11/readme/examples.py) pinned to logical CPU 7. The one-minute load average started at 3.47 and ended at 2.24. This suite measures all trials without the per-build load check used for self-compilation.

The medians across the eight per-program build medians were 5.22 ms for Direct Wasm, 13.45 ms for standalone x64 through wtime-aot, 170.28 ms for goosew through Clang and 81.51 ms for upstream Goose v2026.6 through Clang. The standalone wtime-aot tool has a different digest from December 11. Compare the toolchains within this run. The wtime-aot host for compiler rebuilds has the same digest in both runs.

The runner checks program output against the examples and verifies the Mandelbrot checksum. See the [timing boundaries and inputs](../../2026-12-11/readme/README.md#examples-and-runtime). The JSON records the compiler and tool identities.

## Reproduce

The frozen compiler sources are `0eed9a5485db7a77426656537a6be75a01aea4b2`. The Clang 23.1.5 native compiler, Wasm compiler and wtime-aot binaries are identified by their SHA-256 digests in [the report](repeat.json). The engine uses Rust 1.99.1 and wtime `58fac262e258579772f3b4535919c4a6e9f5e458`.

From the repository root, follow the [December 11 setup](../../2026-12-11/readme/README.md#reproduce) through the private worker checks. Then run the standard configurations on a Linux host with `/proc/pressure/cpu` available.

```sh
python3 bench/results/2026-12-12/self-compile/repeat.py build/bin/goosew
python3 bench/results/2026-12-12/self-compile/repeat.py build/bin/goosew --workers
```

The script writes `build/private-mappings/repeat.json` or `build/private-mappings/workers.json` after each measured invocation. It waits while the machine is busy. For the separate example suite, follow the [example reproduction command](../../2026-12-11/readme/README.md#reproduce) with the tools pinned in `examples.json`.
