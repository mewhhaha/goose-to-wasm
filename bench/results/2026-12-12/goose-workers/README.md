# Two Goose threads rebuilding one compiler

One ordinary Goose `thread_fn` checks lifetimes while the main instance optimizes and emits Wasm. Both use the existing host threading API. This experiment builds a separate compiler under `build/goose-workers`. The shipped compiler and both hosts are unchanged.

The two-job prototype beat the original compiler in **six of six rounds on each engine**. The median of the six within-round speedups was **1.31× on wtime-aot** and **1.27× on V8**. Comparing the same experimental module with one and two jobs gave 1.40× and 1.30× respectively. All 36 builds produced identical bytes.

| Host | Compiler | Median wall time | Median CPU time | Median peak RSS |
| --- | --- | ---: | ---: | ---: |
| wtime-aot | Original | 2.805 s | 6.32 s | 1,021 MiB |
| wtime-aot | Prototype, one job | 3.082 s | 6.68 s | 1,045 MiB |
| wtime-aot | Prototype, two jobs | 2.220 s | 7.25 s | 1,625 MiB |
| V8 | Original | 3.395 s | 5.16 s | 711 MiB |
| V8 | Prototype, one job | 2.955 s | 4.69 s | 714 MiB |
| V8 | Prototype, two jobs | 2.511 s | 5.90 s | 1,617 MiB |

Other work occupied an estimated 4.5 to 15.1 of 16 logical CPUs during these builds, with a median of 8.8. The harness kept every trial. Compare within each round. The independent medians in the table can give a different ratio. The earlier low-contention measurements used a much quieter machine.

The extra instance cost about 605 MiB on wtime-aot and 905 MiB on V8. Total CPU time also rose. After emission, the main instance waited a median 19 microseconds for validation on wtime-aot and 392 milliseconds on V8. Lifetime checking overlaps emission, so adding those stage times would count part of the build twice.

A small next step is a serial retry when optimization needs a lifetime proof. It would extend coverage at the cost of repeating work on those inputs. For a larger redesign, send the worker a compact representation of the typed functions and return the proofs the optimizer needs. That could remove duplicate front-end work and reduce memory. The main instance spent about 0.49 s parsing and type checking on wtime-aot, which gives a sense of the CPU work at stake. Encoding and sending that data could delay validation. Neither follow-up has been measured.

## How the work is split

The main instance reads each file once. It sends paths, file contents and the results of existence checks through typed queues. Both instances parse and type check the same input independently. This duplicates front-end work but avoids copying a large mutable syntax tree between private Wasm memories. The worker runs the complete checker, including lifetime and thread-global validation. The main instance starts generating bytes once it has types. It waits for the worker and discards speculative output on error. The two jobs share one output and compile one program.

[The patch](pipeline.patch) targets a one-shot Direct Wasm build with `--jobs 2` and at least two host threads. An ordinary `--threads 1` host runs the serial path. To respect Goose's worker restrictions, [the build script](prepare.py) separates the checker’s global scratch record into individual fields in the experimental source copy.

This is a benchmark prototype. In particular, deciding whether a function can return a local directly can require lifetime information about its references. The prototype stops if that decision reads a proof that the worker owns. The self-build never hit this guard. A production version needs a serial retry or a way to send those proofs back, plus broader qualification of programs that can fail during speculative optimization.

## Controls and verification

[All timed trials](results.json) used Linux x86-64 on a Ryzen 7 7800X3D, Node 26.13.1 and the same unprofiled native compiler and wtime-aot host as the [December 12 reference](../self-compile/README.md). Sources and standard library are frozen at `0eed9a5485db7a77426656537a6be75a01aea4b2`. Every process starts cold, compiles its guest, reads 48 source files, checks and optimizes the program at `-O2`, and writes Wasm64. There is no daemon, PGO, compiler cache or prepared engine code. The filesystem can be warm. The timer stops at process exit. The harness then compares every byte with the 9,889,200-byte native reference and checks the worker statistics. It rotates all three configurations and reverses the order in adjacent rounds. CPU time includes the engine and all its threads. Memory is process peak RSS.

The wtime-aot guests use the standard unprofiled 256 GiB sparse address space. V8 rejected that ceiling. Equal regions at V8's 16 GiB ceiling ran out of space while lexing. For V8 only, both guests use the same experimental fixed allocation rule. The first 16 local regions have weight 40, the next 368 have weight 8, and globals and remaining locals have weight 1. We chose the tiers after observing capacity failures. The script replaces only the fixed table of region boundaries. It uses no measured high-water marks. V8 results describe this layout only.

[Five focused checks](checks.json) compare exit status, stderr and output with native `goosew`. Invalid syntax, an unknown name and a returned reference to a local must leave no output. An embedded file and a program using Goose workers must compile identically. The worker example also exercises a single-thread host. In the [earlier trial](before-diagnostics.json) V8 dropped the worker’s stderr on an invalid lifetime. The final version sends the rendered message back to the main instance. We also moved the end of the input stream past type checking because `embed_file` can still read files there.

## Reproduce

From the repository root, start with an unused `build/goose-workers` directory name. Use Python 3.12 or newer, Git, patch, WABT's `wasm-objdump`, Node and the [wtime-aot prerequisites](../../../../host/wtime-aot/README.md#build). The scripts record hashes and write results under `build/goose-workers/`.

```sh
export GOOSEW_DAEMON=0
python3 scripts/bootstrap.py --verify
cargo +1.99.1 build --release --manifest-path host/wtime-aot/Cargo.toml
dir=bench/results/2026-12-12/goose-workers
python3 "$dir/prepare.py" build/bin/goosew
python3 "$dir/check.py" build/bin/goosew
python3 "$dir/run.py" build/bin/goosew
```
