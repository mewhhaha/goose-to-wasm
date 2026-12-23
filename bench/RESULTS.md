# Performance results

[One compiler build](#one-compiler-build) · [Examples](#example-builds) · [Portable compiler](#portable-compiler) · [Large projects](#large-projects) · [Runtime](#program-runtime) · [Threads](#thread-scaling) · [Throughput](#compiler-throughput)

Local runs used a Ryzen 7 7800X3D on Linux. Hosted runs identify the guest CPU. Compare results within a workload because the inputs, system load and timing boundaries vary. The December 12 comparison with upstream uses the compiler sources at `aeb051c`. The separate low-contention run uses the same compiler and sources as the December 11 run. The December 17 example builds and December 12 runtime charts compare against upstream Goose v2026.6. The V8 and wtime guest and batch measurements are from December 11. December 8 comparisons used frozen sources and upstream v2026.5 where shown.

Times are medians unless noted. Paired diagonal cuts mark a skipped range on an axis and the bars that cross it. The numbers above those bars give the full times.

## One compiler build

### Compiling goosew with four toolchains

The [December 23 `v2026.6-18` + `wtime-aot v0.18.38` self-build](results/2026-12-23/v2026.6-18-wtime-0.18.38/README.md) compares the published, verified PGO Linux release of `goosew v2026.6-18` (Snapshot 107) and official `wtime-aot v0.18.38` (Goose Edition) with upstream Goose v2026.6 on 82,100 lines of Goose across six GitHub Actions runners (`Xeon 6975P-C`, `EPYC 9V45`, `EPYC 9V74`, two `Xeon 8573C`, and `EPYC 7763` guests). Each runner built the same source at `-O2`. Direct Wasm produces a portable Wasm64 module (`238.7–363.1 ms`, **1,088–1,703×**; single-core `--jobs 1` `378.4–569.9 ms`, **686–1,092×**). The other three paths produce native Linux x64 executables (`goosew` + `wtime-aot v0.18.38` `554.0–960.3 ms`, **469–552×**, `14.06 MB`; `goosew` + Clang `26.57–53.05 s`, **9.8–11.4×**). Each resulting compiler rebuilt an identical reference module. The earlier [`v2026.6-18` + `wtime-aot v0.18.36`](results/2026-12-23/v2026.6-18-wtime-0.18.36/README.md), [`v2026.6-17` + `wtime-aot v0.18.35`](results/2026-12-22/v2026.6-17-wtime-0.18.35/README.md), [`v2026.6-17` + `wtime-aot v0.18.34`](results/2026-12-22/v2026.6-17/README.md), [`v2026.6-16`](results/2026-12-22/v2026.6-16/README.md), pre-release [`main 0acda956`](results/2026-12-22/self-build-0acda956/README.md) (including the preserved rejected `4710c372` worker-THP-off Xeon/EPYC run), [December 21 `v2026.6-12`](results/2026-12-21/v2026.6-12/README.md), [December 20 (`02b015b7`)](results/2026-12-20/self-build-101/README.md), and [Snapshot 98](results/2026-12-17/self-build-98/README.md) self-builds remain archived for comparison.

![Time to compile goosew with four compiler paths on two Linux runners](charts/self_build_release.svg)

### Direct Wasm64 under low contention

The [Snapshot 97 release comparison](results/2026-12-17/snapshot-97/README.md) measured **1,122×** on EPYC 7763 and **827×** on Xeon 6973P-C with the Linux download. Each host used its own upstream Goose and Clang reference. Ryzen took **274.86 ms** from a source build, or **921×**. [Measure and profile this workload](COMPILE_LAB.md).

![Direct Wasm64 compilation speed by host for v2026.6-8](charts/direct_release.svg)

### Building the compiler across targets

The [Snapshot 97 comparison](results/2026-12-17/v2026.6-8/README.md#building-the-compiler) used the same `aeb051c` sources under heavy load. The chart gives the median of 16 direct and in-process wtime-aot trials per configuration and three Clang builds with the runtime cached. An unchanged Clang rebuild took **0.92 s** at `-O2`.

![Elapsed time by target under heavy load](charts/selfhost_speed.svg)

### Checking large inputs

The [paired checks](results/2026-12-17/v2026.6-8/README.md#checking-large-inputs) used identical generated inputs and diagnostics. The bars show median user-mode instructions in millions.

![Instructions per check for four stress cases](charts/release_checks.svg)

### Portable self-builds on Snapshot 97

The [updated comparison](results/2026-12-17/v2026.6-8/README.md#portable-compiler) used the optional parallel compiler without outlining. All engines produced the same Wasm64 output. The older experiments below used their own pinned toolchains and load conditions.

![Native and experimental portable compilers under load](charts/portable_release.svg)

### Earlier low-contention runs on Snapshots 93–95

The [December 17 baseline](results/2026-12-17/direct-wasm64/README.md) compares Snapshots 93–95 on the same `aeb051c` sources. Each build averaged at most two other busy logical CPUs. Snapshot 95 took **299.9 ms** across 8 matched rounds. Black lines show the full ranges.

![Direct Wasm64 build times at low contention](charts/direct_baseline.svg)

The [profile investigation](results/2026-12-17/direct-wasm64/README.md#where-the-extra-instructions-came-from) traced most of the additional instructions to training. Using atomic counters during training reduced Snapshot 95's instruction count from 4.875 to 4.565 billion on this workload. The timing chart uses the original release profiles.

### Atomic training counters

In a new set of 12 low-contention pairs on Ryzen, the [refreshed profile](results/2026-12-17/atomic-training/README.md) brought Direct Wasm64 build time from **282.4 ms to 272.5 ms**. That gives **956×** relative to the separate 260.51 s upstream run. The median time saved within pairs was **3.11%**. This comparison used Snapshot 95. The [Snapshot 96 qualification](../selfhost/results/2026-12-17/snapshot-96/README.md) confirmed a 6.35% instruction reduction with the new seed and profile.

With automatic parallelism, separate four-vCPU runners saved **3.31% on AMD EPYC 9V45** and **2.51% on Intel Xeon 6975P-C** across 30 pairs each. Each hosted build averaged at most 0.50 other busy logical CPUs. Compare the bars within each group.

![Direct Wasm64 self-build times on Ryzen and two hosted runners](charts/atomic_training.svg)

### Higher-concurrency scaling

In matched Clang-23 PGO benchmarks (`origin/main` `e6ace93` vs `v2026.6-4`), dual independent native pools (`g_cpools[2]`), 16-core `--jobs auto`, deferred validation with zero-copy text/tokens, `--target c` / `aot-aarch64` overlap, and multi-worker work-stealing portable Wasm64 emission improved scaling across every concurrent target while reducing `wasm-direct` peak RSS by `32–50 MiB`.

![Matched PGO higher-concurrency self-build scaling across Wasm64, C codegen, aot-x64, and portable Wasm64](charts/concurrency_scaling.svg)

[Matched PGO scaling tables, AArch64 AOT, Node V8, and rejected experiments](results/2026-12-14/higher-concurrency/README.md) · [Next-wave & resident `-O2` daemon results](results/2026-12-14/next-wave/README.md)

### Overlapping checks and native code generation

One job checks lifetimes while seven generate Wasm and compile it for Linux x64. That historical in-process Goose worker (superseded in `v2026.6-17` by built-in `goosew --target aot-x64` overlap with standalone `wtime-aot`) finished ahead of the standard compiler in [all eight matched pairs](results/2026-12-12/cold-tiers/README.md#linux-x64-output). Median paired elapsed time fell **21.7%**. That comparison used wtime `21fc8ba` in the same process as the compiler. Every executable was identical.

![Median Linux x64 self-build at matched load, 1.193 seconds standard and 0.937 seconds with the Goose worker](charts/aot_overlap.svg)

The black lines show the fastest and slowest runs. Shorter bars mean faster builds. A [separate comparison](results/2026-12-12/aot-oneshot/README.md) isolated the cost of retaining compiled functions after a single build. Skipping that work saved 1.8% in elapsed time and 2.3% in peak memory.

### Running the compiler natively or in wtime-aot

Each process compiled the same frozen `aeb051c` source tree to Wasm64 at `-O2` (`9,810,934 B` identical output). Profiled native `goosew` took **0.271 s** with `--jobs auto` (**0.280 s** with eight jobs, **0.437 s** with one job). On the **4.79 MB** `--slim` portable compiler (`--pipeline --outline --bundled-host --worker-arrays --slim`), cold full rebuilds took **0.493 s** on FastCompile with `--jobs auto` (`0.532 s` with three jobs), **0.626 s** on regular `wtime-aot`, **0.814 s** on V8, and **0.421 s** with cached `wtime-aot` machine code.

![Full compiler rebuilds in fresh processes, with and without cached engine code](charts/self_compile.svg)

Bars show medians of eight runs. The black line spans the fastest and slowest runs. Only the cached run reuses engine machine code. [`v2026.6-4` reference runs](results/2026-12-14/v2026.6-4/README.md#reference-runs-80-fresh-builds-8-rounds--10-modes) · [Earlier `v2026.6-3` runs](results/2026-12-13/frame-dispatch/README.md#reference-runs)

### Cold startup on wtime-aot

The portable compiler checks array lifetimes while up to four work-stealing streaming workers optimize and generate Wasm. With `--jobs auto` on FastCompile, the [eight cold reference rebuilds](results/2026-12-14/v2026.6-4/README.md#reference-runs-80-fresh-builds-8-rounds--10-modes) took **0.493 s** at the median (`0.532 s` with three jobs). Lifetime checks took **238 ms**, worker launch took **9.6 ms**, engine translation took **78 ms**, and the parent waited **0.0 ms** on worker join.

![Regular at 0.626 s, FastCompile at 0.570 s with two jobs, 0.532 s with three, and 0.493 s with auto](charts/aot_time.svg)

The chart uses the full comparison above. Each stack averages the two middle trials by elapsed time. The green segment includes guest execution, file I/O and process overhead. With `--jobs auto` on Wasmtime AOT, up to four streaming workers finalize functions during emission so emission never holds up the parent.

FastCompile used **40% fewer instructions** than regular wtime-aot at startup with `--help` (`7.07 B` vs `11.72 B`) and **19% fewer** for a full three-job rebuild (`16.21 B` vs `20.11 B`).

![Startup used 11.72 and 7.07 billion instructions. A full build used 20.11 and 16.21 billion](charts/aot_instructions.svg)

### Compiler validation

[Reusing array shrink checks](results/2026-12-12/validation-reuse/README.md) cut cold two-job wtime-aot rebuild time in all six pairs. Median paired time fell 2.94% and peak memory rose 1.57%. Two-job V8 took 3.94% longer. The cold one-job timing was inconclusive.

[Replaying lifetime operations](results/2026-12-12/lifetime-ops/README.md) reduced lifetime checking instructions by 0.78% and whole-process instructions by about 0.03% on cold wtime-aot builds. The prototype is available separately.

### Experimental workers

The [December 12 worker comparison](results/2026-12-12/self-compile/README.md#experimental-workers) includes a separate serial control under the same load limits. A Linux prototype splits function emission across private Wasm instances. Workers copy the inputs or map the same backing file privately. The runs labeled “Parallel checks” also split lifetime validation. The lighter AOT run skips some engine optimizations.

![Cold build time split between engine compilation, lifetime checks, Wasm emission and other work](charts/compiler_workers.svg)

Each bar shows the median total in seconds. To keep the pieces of the bar consistent with that total, each segment averages the same two middle trials ranked by wall time. Other work includes parsing, type checking, optimization, file I/O and process overhead.

All six worker configurations beat the serial control in every round. The eight-worker run with lighter engine optimization had the lowest median at **1.569 s**. The serial control took **1.971 s**. The [earlier measurements under load](results/2026-12-11/private-mappings/README.md) were less consistent. These configurations require special compiler images and runners.

A [separate two-thread experiment](results/2026-12-12/goose-workers/README.md) uses ordinary Goose queues on the existing hosts. One worker validates lifetimes while the main instance generates Wasm. Across six rounds under heavier load, the median paired speedup over the corresponding serial compiler was **1.31× on wtime-aot** and **1.27× on V8**. Peak memory rose by about 605 and 905 MiB respectively. Both V8 configurations use an experimental fixed memory layout.

The [optional two-job compiler](../selfhost/wasm-jobs/README.md) parses and type checks once, then sends the typed program to a worker for code generation. The [comparison on both hosts](results/2026-12-12/typed-workers/README.md) includes native builds, the earlier worker and one-job controls. Heavy CPU contention makes these times unsuitable for comparison with the chart above.

[Splitting lifetime validation by function](results/2026-12-12/lifetime-workers/README.md) more than doubled peak memory and won just one of four paired self-builds on each engine. The optional compiler keeps its two-job policy.

### Worker memory

The [ordinary two-job compiler on wtime-aot](results/2026-12-12/cow-jobs/README.md) used **97 MiB less** sampled peak memory when the host released its temporary argument buffer as soon as the worker received it. Copy-on-write saved more memory in a separate experiment. Neither approach reliably shortened the self-build.

[Direct access to compiler tables](results/2026-12-12/direct-tables/README.md) saved **346 MiB** of sampled peak memory on the two-job build compared with the regular wtime-aot host. Huge page advice brought the emitter launch below 1 ms, with no consistent full-build speedup. This experiment uses a separate guest and Linux runner.

With four workers, mapping saved **647 MiB** of sampled peak memory. Copying took 1.701 s at the median and mapping took 1.667 s. This separate run sampled Linux proportional set size about every 20 ms.

![Peak memory with copied and privately mapped inputs](charts/worker_memory.svg)

## Example builds

The first bar measures time to produce a Wasm module. The other three measure time to produce a Linux executable. Each example ran six times at `-O2` on December 17 with all 16 logical CPUs available. The chart takes the median of the eight program medians. Only runtime objects were cached on the Clang paths.

![Median build time for Direct Wasm, wtime-aot x64 and two Clang toolchains](charts/build_comparison.svg)

### Wasm and standalone x64

The native compiler emits Wasm directly. Producing the x64 executable adds a wtime-aot invocation.

![Build times for eight examples as Wasm modules and x64 executables](charts/everyday_dev_loop.svg)

### Native C

The default `goosew --target c --run --cc clang` driver compiles generated files concurrently and caches objects individually. Upstream Goose v2026.6 caches the runtime and recompiles program code on each build. All times include linking and exclude program execution.

![Clang build times with an empty cache, a cached runtime and unchanged sources](charts/clang_cache.svg)

The overview and per-program chart use a separate run with only the runtime cached. The median was **212.80 ms** in Snapshot 96 and **203.60 ms** in Snapshot 97. Load varied substantially between trials. The [December 16 single-CPU comparison](results/2026-12-16/native-c/README.md#single-cpu-comparison) covers an earlier change.

![Default Clang build times for each program with only the runtime cached](charts/clang_default.svg)

[December 17 methodology](results/2026-12-17/v2026.6-8/README.md#eight-example-programs) · [Interleaved builds](results/2026-12-17/v2026.6-8/interleaved.json) · [Cache trials](results/2026-12-17/v2026.6-8/cache.json)

## Portable compiler

The same Wasm64 compiler built at `-O2` compiles each example to wasm32 at `-O0`. These times cover execution inside the engine and exclude startup. The wtime-aot run uses a prepared compiler.

![Guest execution times for maze and sorting on V8, wtime and wtime-aot](charts/hosted_builds.svg)

### Batching on V8

The 64 builds took **1.08 s** together and **18.19 s** in separate launches. These measurements include startup. Batching saves repeated Node launches while giving each program a fresh Wasm instance and its own compiler checks.

![Total Node process times for 8, 32 and 64 builds, separately and in one batch](charts/node_batches.svg)

The smallest batch compiles eight examples. The larger batches vary address width, optimization and debug settings. Compare the two methods at the same batch size because machine load changed between runs. [Batch command on main](../docs/TARGET.md#building-several-programs-on-v8) · [Inputs and measurements](results/2026-12-11/readme/README.md#portable-compiler)

## Large projects

Native `goosew` compiles the compiler source tree and a frozen copy of `squid-lang` with eight jobs. The C timings end at source emission, before compiling or linking the executable.

![Full Wasm64 and C builds on selfhost and squid-lang](charts/large_builds.svg)

### Rebuilding after an edit

Watch and daemon runs start from a resident compiler. A scalar edit changes a value. A structural edit changes the body of a function. Both produce Wasm64 at `-O0`.

![Time from an edit to new Wasm output using watch and daemon modes](charts/warm_edits.svg)

### Native executables

Splitting C output into units lets Clang reuse unchanged objects. Each bar includes the time to emit C and all remaining work through the finished executable.

![Split C and Clang build times for cold, edited and unchanged programs](charts/split_builds.svg)

The standalone x64 comparison starts with native `goosew` and produces a Linux executable through wtime-aot. The cached run reuses a previous build of the same inputs.

![Cold and cached x64 executable build times for the compiler](charts/aot_builds.svg)

[December 8 methods and source revisions](results/2026-12-08/compile-speed-campaign/README.md) · [Measurements](results/2026-12-08/compile-speed-campaign/results.json)

## Program runtime

Each native binary starts in a new process. Wasmtime runs a prepared module inside an existing process. Sorting takes considerably longer than the other four programs, so the scale skips the empty interval between 8 and 34 ms.

![Running five programs on one CPU with four toolchains](charts/program_runtime.svg)

The larger Mandelbrot case measures only the calculation on each target. It took **2.12 s** through wtime-aot and **2.49 s** with upstream Goose and Clang.

![Single-thread time for the 2048 by 2048 Mandelbrot kernel](charts/mandelbrot.svg)

[Checksums and timing boundaries](results/2026-12-12/self-compile/README.md#examples-and-runtime) · [Measurements](results/2026-12-12/self-compile/examples.json)

## Thread scaling

Workers render independent tiles of one image. At eight threads the Wasm32 module took **87.9 ms** on wtime-aot. The numbers 32 and 64 denote Wasm address width. Node and the Web Worker harness use `--no-liftoff` for this image.

![Eight-thread render time for the same 1536 by 1536 image](charts/thread_wall.svg)

Each line starts at the host's own single-thread time. The labels show speedup at 16 threads. Dashed lines distinguish memory64 from wasm32 on hosts with both measurements.

![Mandelbrot speedup from one to sixteen threads](charts/thread_scaling.svg)

The wtime interpreter uses a smaller image. Going from one to 16 threads gave **6.57×** speedup on wasm32 and **6.70×** on memory64.

![Interpreter runtime for the smaller image at each thread count](charts/interpreter_threads.svg)

### Queue transfers

Workers transfer 10,000 messages of 1 KiB each. AOT denotes wtime-aot. Both native toolchains use Clang.

![Typed queue timings for native executables and Wasm hosts](charts/worker_costs.svg)

The JavaScript measurements use the later shared-buffer implementation with default V8 settings.

![Node and Web Worker shared queue timings](charts/js_queues.svg)

### Private memory

Eight workers allocate 32 MiB or 512 MiB in total. The Wasm runs use private wasm32 memories. The JavaScript hosts use `--no-liftoff` here.

![Elapsed time at two levels of live worker memory](charts/memory_isolation.svg)

[December 8 thread measurements](results/2026-12-08/wasm-threads/README.md) · [Raw data](results/2026-12-08/wasm-threads/results.json) · [JavaScript queue data](results/2026-12-08/wasm-threads/js_sab_followup.json)

## Compiler throughput

This workload always builds **eight independent copies** of the compiler. At eight threads wtime-aot finished all eight in **2.34 s** using wasm32.

![Wall time to complete eight independent compiler builds on eight threads](charts/compiler_throughput.svg)

More threads let the copies run concurrently. Speedup measures how quickly the whole queue finishes relative to one thread on the same host.

![Speedup for eight compiler builds from one to eight threads](charts/compiler_scaling.svg)

[December 8 throughput measurements](results/2026-12-08/selfhost-threads/README.md) · [Raw data](results/2026-12-08/selfhost-threads/results.json)

## Rebuild the charts

Run `python3 bench/readme_charts.py` from the repository root with Python 3.10 or later. Add `--check` to verify the committed SVGs against their JSON inputs. The script uses the standard library and leaves the original reports intact.

[Benchmark methods](README.md) · [Earlier measurements, rejected experiments and releases](ARCHIVE.md) · [Project README](../README.md)
