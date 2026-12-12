# Splitting lifetime validation in the Wasm compiler

[Reproduce the experiment](#reproduce) · [Timings and hashes](results.json) · [Correctness checks](checks.json) · [Goose worker](validation.goose) · [Compiler changes](validation.patch)

**Keep the two-job compiler for self-builds.** The split version used native's dependency planner to run up to four validators alongside one emitter. It lost three of four paired rebuilds on each host and more than doubled peak memory. We kept it here as a reproducible experiment. The [optional compiler](../../../../selfhost/wasm-jobs/README.md) and standard bundle are unchanged.

## Rebuilds with bounded result buffers

| Engine | Compiler | Wall | Lifetime stage | CPU | Peak RSS |
| --- | --- | ---: | ---: | ---: | ---: |
| wtime-aot | Two-job reference | 4.672 s | 1.653 s | 7.944 s | 1,604 MiB |
| wtime-aot | Four validators and emitter | 5.496 s | 2.452 s | 9.200 s | 3,269 MiB |
| V8 | Two-job reference | 5.123 s | 3.516 s | 6.488 s | 1,379 MiB |
| V8 | Four validators and emitter | 5.301 s | 3.353 s | 8.240 s | 3,355 MiB |

All 16 outputs matched the native reference byte for byte. The table shows independent medians. Within each round we divided the split wall time by the reference wall time. The median of those ratios showed **9% slower builds on wtime-aot** and **5% slower builds on V8**. CPU time rose by 15% and 29% using the same calculation. The machine was busy, with other work using a median of 14.42 of 16 logical CPUs. These ratios describe this run and should not be extrapolated to an idle machine.

The launch intervals alone took a median of 144 ms on wtime-aot and 197 ms on V8. The split path merged 1,892 of 2,965 contexts in the frozen workload. The parent still had to finish the remaining checks. The [separate correctness run](checks.json) also verified identical diagnostics and no emitted file for an invalidated live reference. When we deliberately trapped one validator, the parent recovered and both engines produced the correct compiler bytes.

## Earlier comparison with two controls

The [earlier trial](uncapped.json) used result buffers sized in proportion to discovered effects. All 32 timed outputs matched. With four validators and a concurrent emitter, this version beat the existing two-job compiler in only one of four rounds on each host. It used more CPU time and more than twice the peak memory.

| Engine | Compiler | Validators | Wall | Lifetime stage | CPU | Peak RSS |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| wtime-aot | Two-job reference | 1 | 4.766 s | 1.980 s | 8.068 s | 1,418 MiB |
| wtime-aot | Split guest, `-j 2` | 1 | 4.926 s | 2.072 s | 8.400 s | 1,481 MiB |
| wtime-aot | Split guest, `-j 3` | 2 | 4.834 s | 2.264 s | 8.951 s | 2,085 MiB |
| wtime-aot | Split guest, `-j 8` | 4 | 4.609 s | 2.150 s | 9.459 s | 3,080 MiB |
| V8 | Two-job reference | 1 | 4.803 s | 2.967 s | 6.547 s | 1,288 MiB |
| V8 | Split guest, `-j 2` | 1 | 5.003 s | 3.129 s | 6.691 s | 1,524 MiB |
| V8 | Split guest, `-j 3` | 2 | 6.960 s | 3.996 s | 8.254 s | 2,168 MiB |
| V8 | Split guest, `-j 8` | 4 | 5.117 s | 3.229 s | 8.453 s | 3,123 MiB |

On wtime-aot the four-validator run has a lower independent wall median, but the paired speedup over the reference was **0.94×**. On V8 it was **0.92×**. Within the same split binary, increasing the job limit from two to eight won two of four rounds on each engine (1.05× and 0.99× paired, respectively). Background use had a median of 14.28 of 16 logical CPUs. These runs give no reliable wall-time advantage.

Each row shows the median of four cold processes. CPU time includes the host and all its threads. Memory is process peak RSS. The [harness](measure.py) rotates the modes through every position, alternates engines and records background CPU use in both comparisons. Paired speedups use the median of the four within-round ratios. Scheduling varied substantially even within rounds. Compare rows within this experiment only.

The two-job reference is the [existing compiler](../../../../selfhost/wasm-jobs/README.md) at `0b29bf4`. Its emission worker runs concurrently with lifetime checking in the parent. The second control runs the new compiler with extra validation workers disabled, so it pays the cost of loading the new code. We used the same Linux Ryzen 7 7800X3D machine, Node 26.13.1, wtime-aot and unprofiled native compiler (`6245300bc079e73595d896f7cb11b6731a1e80f84ebabf828b3a1cd062d18b33`) as the [earlier measurements](../typed-workers/README.md). Every guest on a given engine uses the same fixed memory rule. V8 has the experimental 16 GiB layout and wtime-aot uses sparse 256 GiB memory.

Each trial reads the full source tree frozen at `0eed9a5485db7a77426656537a6be75a01aea4b2`, checks and optimizes it at `-O2` and writes Wasm64. Timing includes loading and compiling the guest, writing the file and process teardown. No profile, build cache, precompiled engine code, daemon or watch session was used. Filesystem caches could be warm. The harness deletes the old output, checks every byte against the 9,889,200-byte native reference after timing and rejects unexpected workers or fallbacks.

## What runs in parallel

1. The parent parses and type checks once, launches the existing emission worker and discovers the lifetime relationships. The native planner groups mutually recursive function calls and estimates work per group. One function may need several checks when called with different arguments.
2. The planner makes up to four groups of checks. The parent launches the largest groups first using ordinary Goose `thread_spawn_contained`. Each worker receives private copies of the typed program and lifetime tables. The parent processes the remaining groups. There are no changes to either host.
3. Each worker returns one typed message with the used portions of the native validator's eight result tables. The parent restores the planned order before merging. The ordinary root traversal still checks outstanding calls, including any missing worker results. Native's serial retry handles validation errors. The parent alone can write the output.

The test compiler uses one emitter and up to four validators including the parent. `--jobs 3` permits one extra validator, `--jobs 4` permits two and `--jobs 5` or higher permits three. The host's `--threads` also limits concurrency. `--jobs auto` keeps the previous two-job policy. The native planner requires at least 128 lifetime contexts and can decline unsuitable work.

## What limited the speedup

The [initial trace](stages.log) recorded 2,965 contexts in discovery. In one heavily contended wtime-aot run the final root walk took 2.588 of 5.021 seconds of lifetime checking. Even perfect four-way division of that walk could only remove about 39% of lifetime time before overhead. The trace gives cumulative milliseconds, frame counts and context counts. Its bucket timings are individual durations with exported frame counts. Those preliminary buckets ran serially to inspect native's plan.

- The [first single-wave version](screen.json) left the largest bucket in the parent. With just two validators V8 exhausted a fixed region in the lifetime effect table. A separate change to enlarge the outer 32 regions moved the failure to the typed memo table. We discarded that layout.
- [Two waves](twowaves.json) covered 2,961 contexts but required a fresh copy for the second wave. [Four smaller buckets in one wave](balanced.json) kept the same grouping across thread limits and let the parent send the largest buckets first.
- The [last trial before the full comparison](lean.json) also avoided preparing native parallel batches that only run serially inside Wasm. This is the `lean` guest in the earlier four-mode comparison. It merged 2,598 contexts and left the remaining work to the root walk.

In the earlier four-mode comparison at the higher job limit, the median time the parent spent launching validators was 436 ms on wtime-aot and 279 ms on V8. The median wait and receive time was another 324 ms and 484 ms, respectively. These intervals include scheduling delays. Worker execution overlaps parent work, so adding every worker time would count some intervals twice.

The split compiler itself is a larger input than the original frozen workload. When V8 tried to build it with three host threads, allocating the output alternative table exhausted a fixed region. We capped each bucket at 8,192 effects, which also bounds the related set and alternative tables. The native exporter stops on a full buffer and only publishes complete frames. The root traversal checks whatever remains. Both engines then rebuilt the worker-enabled compiler byte for byte with host limits of two, three and eight threads.

## Next options

Keeping the two-job build avoids the additional copies. A small follow-up could reuse one validation worker across waves to reduce launches. It would keep a large instance alive and still have to send changed state. A larger redesign would send compact per-function inputs and dependency summaries instead of the full typed program and lifetime tables. It could reduce both CPU time and memory, but it would require tracking which facts a callee depends on and verifying the ordered merge against the native checker. Neither change has a measured speedup.

## Reproduce

Use the [previous experiment's prerequisites](../goose-workers/README.md#reproduce) and an unused `build/life-jobs` directory. From the repository root with a bootstrapped native compiler and the release wtime-aot host installed, run the following.

```sh
export GOOSEW_DAEMON=0
dir=bench/results/2026-12-12/lifetime-workers
python3 "$dir/prepare.py" build/bin/goosew
python3 "$dir/measure.py"
python3 "$dir/verify.py" build/bin/goosew
```

[Preparation](prepare.py) builds the original target, two-job controls and split guests. In `build/life-jobs`, use `lean.wasm` with wtime-aot or `vlean.wasm` with Node. The [run examples](../../../../selfhost/wasm-jobs/README.md#build-and-run) apply with those guest paths and an explicit job count. The [verification script](verify.py) separately exercises the worker-enabled compiler's own sources, a lifetime error and a deliberate worker failure.

To reproduce the earlier four-mode comparison, start in a fresh checkout with an empty build directory for this experiment. Add `--uncapped` to both the preparation and measurement commands. The earlier guest can exhaust a fixed region when compiling its own modified sources under V8. Use the default bounded guest for verification.
