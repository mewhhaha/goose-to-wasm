# Parallel Wasm body finalization

The three-job compiler finished sooner in **five of eight rounds** against the two-job compiler on FastCompile. The median time saving within rounds was **2.9%**. Emission took **18.6% less time** by the same measure. Lifetime checking ran concurrently and absorbed part of that gain.

[All 24 runs](triples.json) · [Harness](bench.py) · [Worker implementation](../../../../selfhost/wasm-jobs/finalize.goose)

| Median | Regular, 2 jobs | FastCompile, 2 jobs | FastCompile, 3 jobs |
| --- | ---: | ---: | ---: |
| Process seconds | 2.751 | 2.426 | 2.333 |
| Engine translation, ms | 965 | 491 | 495 |
| Guest execution, ms | 1720 | 1891 | 1811 |
| Optimization, ms | 246 | 274 | 259 |
| Wasm backend, ms | 853 | 935 | 748 |
| Lifetime checks, ms | 1066 | 1199 | 1205 |
| Wait for emitter, ms | 110.27 | 107.69 | 0.01 |
| CPU seconds | 7.644 | 5.685 | 5.723 |
| User instructions, billions | 54.53 | 46.37 | 46.47 |
| Peak RSS, MiB | 1,554 | 1,225 | 1,219 |
| Other busy logical CPUs | 10.46 | 10.73 | 10.68 |

Each column uses independent medians. A paired percentage uses the median of 100 × (1 − candidate / reference) for matching rounds. Guest phases overlap. Adding their times would count some work twice.

We rotated the three modes and reversed the order on alternate rounds. Each trial started a new host process with eight available Goose threads. It translated the compiler, read the same frozen sources at `aeb051c`, compiled the complete program at `-O2` and wrote a Wasm64 module. No daemon, profile, precompiled machine code or output cache participated. Filesystem caches could remain warm. Outside the timer, the harness compared all 9,892,635 output bytes, checked that the emitter ran and verified 2,913 finalized bodies for the pipeline and zero for the controls.

## What changed

The parent checks lifetimes while the emitter optimizes and lowers functions. Previously the emitter paused after lowering each function to analyze locals, remove unnecessary instructions and rewrite its bytes. In a [timed probe](diagnostic.json), that last step took 269 of 1,105 ms in the backend. Instrumentation and load affect the absolute times. Applied to the earlier 701 ms median, this suggested an upper bound near 170 ms before communication costs. The prior 203 ms join left room to overlap most of it.

The [optional compiler](../../../../selfhost/wasm-jobs/README.md#parallel-body-finalization) gives this step to a third Goose thread. Each worker has its own instance and private linear memory. The finalizer receives resolved code, locals and instruction events for one definition at a time. It returns groups of 32 finished bodies in order. The emitter can be up to 64 functions ahead. The module layout and final write stay with their existing owners. No engine changes are required.

The [first prototype](pipe.patch) returned all bodies in a single message and had no limit on in-flight work. The bounded version can start copying the results earlier, caps the number of outstanding functions and lets a failed peer time out. The limit is a function count. A single function may still be large. The 512-function threshold is a heuristic. We only enable this path with an explicit request for three or more jobs in a pipeline build.

## Load and limits

[Eight pairs during qualification](loaded.json) showed a 5.3% median reduction in elapsed time within pairs. The pipeline won eight times, with less background activity seven times. The table above comes from a second test with the regular host included. Background work used about 10–11 logical CPUs, including concurrent native conformance builds. Neither set estimates a quiet-machine time.

For comparison, the [earlier two-job run](../cold-tiers/README.md) measured 1.639 s on FastCompile with about three other CPUs busy. We could not reproduce those conditions for a full set of three-job trials. The 1.5 s milestone and 205 ms stretch target remain unverified.

The immediate option is to use the extra worker when the parent spends time waiting for emission. It costs a private instance and extra copies, with a 0.21% increase in total instructions here. The next architectural step would be to reduce lifetime-checking work while preserving every proof. Even if emission finished instantly, the parent would still have spent about 1.2 s checking lifetimes under this load. Compact per-function summaries could let validators avoid copying the entire program. This requires changes to how the checker records dependencies and a comparison of the resulting analysis state. Its benefit is unmeasured.

### Runtime tiering

The [research patch](tier.patch) adapts wtime's existing x64 tiering to the Store interface for this one experiment. It counts function entries independently in each private instance, compiles hot functions in the background and publishes replacements at synchronous host calls. The [extra polling variant](tick.patch) calls the clock once per 32 definitions to increase the opportunities to install code during emission.

[Four rounds](tiers.json) · [Installed batches](tiers.log)

| FastCompile variant | User instructions, billions | CPU seconds | Peak RSS, MiB |
| --- | ---: | ---: | ---: |
| Current | 46.37 | 6.05 | 1,223 |
| Entry counters only | 46.87 | 6.17 | 1,353 |
| Promote after 128 entries | 53.06 | 6.98 | 1,339 |
| 128 with extra polls | 52.22 | 6.94 | 1,346 |
| 8,192 with extra polls | 50.67 | 6.75 | 1,340 |

About 14 other logical CPUs were busy. Elapsed times were too noisy to resolve small gains. Even the higher threshold added 9.3% more instructions and consumed more CPU than the current host. The extra optimization work is paid during the same process, and functions that become hot late have little time to benefit. The runner also logged installations to stderr. This result is specific to one-shot compilation.

In the [first screen](screen.json) and [higher-threshold retry](narrow.json), some promotions failed because wtime could not place the new code close enough to the original. See the [first](screen.log) and [second](narrow.log) logs. The last run held a 64 MiB allocation during instantiation and released it before execution. No mapping failures were logged in that run. This is a placement experiment, with no guarantee of future placement. The patch assumes the exact benchmark guests, including their unused table, and omits production integration for trap ranges and general Store lifetimes. It is archived for review only. No runtime patch is applied by the pipeline builder.

## Verification

The [worker checks](verification.json) compared results with native compilation on the regular wtime-aot host and V8. They cover diagnostics, proof fallback, coroutines, embed files and typed queues. A 518-function Wasm32 case used the finalizer on three jobs and skipped it on two jobs or two host threads. Both engines rebuilt the pipeline compiler itself with 2,919 user functions, producing the same 10,061,603-byte guest as the native builder.

We also [injected a failure](fallback.json) by asserting `n < batch` inside the first `if n == batch` branch of the finalizer. The parent completed the frozen rebuild with `worker_used=false`, empty stderr and byte-identical output. This exercised the speculative worker failure path independently of ordinary success cases.

[Qualification](qualification.json) used the unprofiled fixed-point compiler. The regular wtime-aot runner was in the AOT host slot, and conformance used the Rust Wasmtime host. The unmodified compiler had zero differing outputs across 10,721 comparisons. There were no unexpected failures in the default or memory64 contracts. All 54 native checks passed. The unit suite ran 247 tests with two skips. The optional worker checks above cover the compiler built from patched sources.

## Reproduction

Use Linux x86-64 with permission for user-mode performance counters. We used a Ryzen 7 7800X3D, Python 3.14, Rust 1.99.1 and Node 26.13.1. Start with the [cold-runner preparation](../cold-tiers/README.md#verification-and-reproduction) through the build of `verified`. This provides the unprofiled native builder at `2d16f91`, the two-job guest, both hosts and the reference output. The compiler source before this change was `b73d56f`. The two-job guest still has SHA-256 `53339350473a6cb84f13efad181f3f6ff341f56bd083811e8c7bd0150e49f314`.

```sh
P=bench/results/2026-12-12/online-emission
export GOOSEW_DAEMON=0
python3 -B selfhost/wasm-jobs/build.py --compiler "$GW" --pipeline -o "$X/batch.wasm"
python3 -B selfhost/wasm-jobs/build.py --compiler "$GW" --pipeline --v8 -o "$X/vbatch.wasm"
python3 -B selfhost/wasm-jobs/check.py --pipeline "$GW" "$X/batch.wasm" "$X/vbatch.wasm" "$X/verification.json"
python3 -B "$P/bench.py" "$X" "$X/loaded.json" 8 current,verified,base.wasm,2 pipeline,verified,batch.wasm,3
python3 -B "$P/bench.py" "$X" "$X/triples.json" 8 standard,stock,base.wasm,2 quick,verified,base.wasm,2 pipeline,verified,batch.wasm,3
```

The [probe](probe.patch), [polling](tick.patch) and [initial pipeline](pipe.patch) patches apply separately to a fresh copy of the compiler sources before building the two-job guest. The initial prototype always launched the extra worker for the benchmark despite requesting two jobs. Its samples are excluded from the bounded comparison.

The tiering diff records changes to the scratch `engine` and `runner` directories prepared by the [cold builder](../../../../host/wtime-aot/cold/build.py). The starting point applied `quick.patch` and `host.patch`, selected `OptLevel::FastCompile`, used the timing label `wtime-aot x64 tier probe` and retained the original cold runner name and stamp. The counter-only and higher-threshold wrappers set `TIER_MIN` to 0 and 8192 respectively. The default is 128. The earlier attempts omitted the temporary allocation and its matching drop.
