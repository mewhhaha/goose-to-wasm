# Performance results

[One compiler build](#one-compiler-build) · [Examples](#example-builds) · [Portable compiler](#portable-compiler) · [Large projects](#large-projects) · [Runtime](#program-runtime) · [Threads](#thread-scaling) · [Throughput](#compiler-throughput)

Each chart shows the latest matched measurements for its workload. All runs used a Ryzen 7 7800X3D on Linux. Machine load, input revisions and timing boundaries differ between suites. The December 11 runs use the current compiler sources at `f3da783`. The December 8 comparisons retain their original frozen workloads and upstream v2026.5 reference where shown.

## One compiler build

How long does it take to rebuild `goosew` itself? Every run reads the entire source tree, checks it, optimizes it and writes a Wasm64 module. In the first two rows, the compiler runs natively. In the last two, wtime-aot runs the compiler as a Wasm program.

![Wall time for one full compiler rebuild](charts/self_compile.svg)

The cold median includes engine compilation. The cached run starts with prepared machine code for the compiler. Both build the program from scratch. [Run details and raw data](results/2026-12-11/readme/README.md#one-full-build) · [Memory limit for this workload](../host/wtime-aot/README.md#rebuild-the-compiler-inside-wtime-aot)

### Experimental workers

The standard Wasm compiler runs serially. A Linux prototype splits function emission across private Wasm instances. Workers can copy the inputs or map the same backing file privately. The parallel checks rows also split lifetime validation. The lighter AOT row skips some engine optimizations.

![Full builds, phase times and sampled peak memory for the experimental runners](charts/compiler_workers.svg)

With four workers, mapping saved about **690 MiB** of sampled peak memory. Median full-build times were almost identical. Eight mapped workers had the lowest median in this run and lost to the standard runner in most rounds of the [earlier, busier run](results/2026-12-11/private-mappings/README.md). These configurations require special compiler images and runners.

## Example builds

The native compiler produces either Wasm directly, an x64 executable through wtime-aot, or C that Clang compiles and links. The upstream column uses Goose v2026.6 and Clang. Each row represents five rounds on one CPU.

![Build times for eight examples at -O2](charts/everyday_dev_loop.svg)

[Build and runtime methods](results/2026-12-11/readme/README.md#examples-and-runtime) · [All trials](results/2026-12-11/readme/examples.json)

## Portable compiler

The top panel times the compiler running inside each engine. The lower panel measures the entire Node process, including startup. Batching saves repeated launches. Each program still gets a fresh Wasm instance and its own compiler checks.

![Guest time for single builds and process time for batches on V8](charts/hosted_builds.svg)

The eight-build batch compiles eight examples. The larger batches vary address width, optimization and debug settings. The 64 builds took **1.08 s** together and **18.19 s** in separate launches. Compare the two methods within each row because machine load changed between batch sizes. [Batch command on main](../docs/TARGET.md#building-several-programs-on-v8) · [Inputs and measurements](results/2026-12-11/readme/README.md#portable-compiler)

## Large projects

Here native `goosew` compiles the compiler source tree and a frozen copy of `squid-lang`. Watch and daemon times start from a running compiler. A scalar edit changes a value. A structural edit changes the body of a function. The bottom panel measures producing a standalone executable through wtime-aot.

![Warm edits, full Wasm and C builds, split C builds and standalone x64 executables](charts/large_builds.svg)

[December 8 methods and source revisions](results/2026-12-08/compile-speed-campaign/README.md) · [Measurements](results/2026-12-08/compile-speed-campaign/results.json)

## Program runtime

How fast does the resulting program run? The first five rows include process launch for native binaries. Wasmtime runs a prepared module inside an existing process. The 2048 × 2048 Mandelbrot row measures only the calculation on each target. It took **2.24 s** through wtime-aot and **2.38 s** with upstream Goose and Clang.

![Median running time for five examples and the Mandelbrot kernel](charts/program_runtime.svg)

[Checksums and timing boundaries](results/2026-12-11/readme/README.md#examples-and-runtime) · [Measurements](results/2026-12-11/readme/examples.json)

## Thread scaling

Workers render independent tiles of one image. The interpreter uses a smaller image, so its speedup is relative to its own single-thread run. At eight threads the Wasm32 module took **87.9 ms** on wtime-aot.

![Mandelbrot wall times and speedups from one to sixteen threads](charts/thread_scaling.svg)

A second workload passes messages through typed queues. A third allocates private memory across eight workers. The browser rows use the Web Worker harness. The queue rows use the later shared-buffer measurements for JavaScript.

![Queue transfer times and worker memory tests](charts/worker_costs.svg)

[December 8 thread measurements](results/2026-12-08/wasm-threads/README.md) · [Raw data](results/2026-12-08/wasm-threads/results.json) · [JavaScript queue data](results/2026-12-08/wasm-threads/js_sab_followup.json)

## Compiler throughput

This workload always builds **eight independent copies** of the compiler. More threads let the copies run concurrently. The speedup describes how quickly the whole queue finishes.

![Wall time to complete eight independent compiler builds](charts/compiler_throughput.svg)

[December 8 throughput measurements](results/2026-12-08/selfhost-threads/README.md) · [Raw data](results/2026-12-08/selfhost-threads/results.json)

## Rebuild the charts

Run `python3 bench/readme_charts.py` from the repository root with Python 3.10 or later. Add `--check` to verify the committed SVGs against their JSON inputs. The script uses the standard library and leaves the original reports intact.

[Benchmark methods](README.md) · [Earlier measurements, rejected experiments and releases](ARCHIVE.md) · [Project README](../README.md)
