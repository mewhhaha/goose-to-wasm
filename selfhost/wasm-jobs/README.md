# A Wasm compiler with parallel jobs

This optional compiler uses Goose's ordinary `thread_fn` and typed queues. It reads, parses and type checks each program once. The parent checks lifetimes and thread globals while a worker optimizes the typed program and generates Wasm. Only the parent can report diagnostics or write output.

Use the same `--jobs` or `-j` argument as native `goosew`. The default build uses up to two compiler threads. The [optional pipeline](#parallel-body-finalization) scales up to six jobs (`Emit-0` plus up to four work-stealing streaming workers) on large inputs. The [experiment with up to four validators](../../bench/results/2026-12-12/lifetime-workers/README.md) used more memory without a consistent speedup on either host.

| Setting | Behavior |
| --- | --- |
| `--jobs auto` or omitted | Try the worker at 32,768 parsed nodes or more; `--pipeline` scales Wasmtime AOT builds to `min(hw, 6)` jobs while `--v8` keeps `Emit-0` only (avoiding Node per-isolate startup cost). |
| `--jobs 1` or host `--threads 1` | Always compile serially. |
| `--jobs 2` through `--jobs 64` | Try the worker even for small programs if two host threads are available; `--pipeline` uses `min(jobs, hw) - 2` (capped at `4`) streaming workers for `jobs >= 3`. |

The threshold is a heuristic. Use one job for small inputs or tight memory limits. `--threads` controls the host's reported capacity. Pass it before `--` and pass the compiler's `--jobs` after it.

## Build and run

Start at the repository root with a [bootstrapped compiler](../README.md#bootstrap), Python 3 and GNU patch. The builder applies [the driver changes](driver.patch) to a temporary source copy, adds [the worker](emission.goose) and compiles that copy. The native compiler and the default portable bundle keep their existing behavior.

For [wtime-aot](../../host/wtime-aot/README.md#build), use the sparse memory64 configuration. The 256 GiB limit applies to each instance's virtual address space.

```sh
python3 selfhost/wasm-jobs/build.py -o build/jobs.wasm
host/wtime-aot/target/release/goose-wtime-aot --threads 8 --memory-limit-mib 262144 \
  build/jobs.wasm -- selfhost/main.goose --stdlib stdlib --jobs auto \
  --wasm-memory64 --wasm-max-pages 4194304 -O2 --wasm-stats build/aot.json -o build/aot-out.wasm
```

For Node 26 with V8, install WABT for `wasm-objdump`. The `--v8` build gives outer local arrays more space under the engine's 16 GiB ceiling. This experimental fixed layout uses the [same static rule as the earlier tests](../../bench/results/2026-12-12/goose-workers/README.md#controls-and-verification). It can exhaust a region on other workloads. Both examples emit the same large memory64 output. V8 only executes the compiler built with the smaller ceiling.

```sh
python3 selfhost/wasm-jobs/build.py --v8 -o build/vjobs.wasm
node scripts/run_wasm.mjs --threads 8 build/vjobs.wasm -- selfhost/main.goose --stdlib stdlib \
  --jobs 8 --wasm-memory64 --wasm-max-pages 4194304 -O2 --wasm-stats build/v8.json -o build/v8-out.wasm
cmp build/aot-out.wasm build/v8-out.wasm
```

## Smaller compiler modules

Add `--outline` to the builder to share Wasm code for opening empty array regions, appending literal bytes and growing memory. It also lets the compiler keep more record fields in Wasm locals and omit unused array forwarding helpers. If the program uses forwarding, the compiler retries with those helpers enabled.

Add `--slim` to omit the native C backend, embedded guide docs, and watch/daemon loops for a smaller Wasm-only image (`~4.79 MB` when combined with `--pipeline --outline --bundled-host --worker-arrays`, `-20.7%` vs standard).

Add `--bundled-host` when using the supplied runners. The compiler can then use simpler array accesses if the source has no special array layouts and every import meets the host contract. This changes how the **compiler itself** is built. Its output still uses the normal code generator unless you also pass `--wasm-outline` or `--wasm-bundled-host` when compiling your program. Smaller modules can reduce the time wtime-aot spends translating the compiler at startup. See the [time, size and output checks](../../bench/results/2026-12-13/regions/README.md).

```sh
python3 selfhost/wasm-jobs/build.py --pipeline --outline --bundled-host -o build/compact.wasm
python3 selfhost/wasm-jobs/build.py --pipeline --outline --bundled-host --v8 -o build/vcompact.wasm
python3 selfhost/wasm-jobs/check.py --pipeline --outline --bundled-host --no-cache \
  build/bin/goosew build/compact.wasm build/vcompact.wasm build/compact-checks.json
```

Use `--runner PATH` on the last command to check a different wtime-aot host. The check compares diagnostics, program output files and the compiler's own bytes across native, wtime-aot and V8.

## Transferring compiler tables

With `--worker-arrays`, the host copies large syntax and type tables into their
final regions in a worker. This saves space for the tables in both the
sending and receiving packets. Smaller arrays (under 64 KiB) stay in the
packet. Each worker keeps a private copy. The option
builds the compiler with [two additional host imports](../../docs/TARGET.md#separate-worker-arrays).
Rebuild the runner first and use the matching JavaScript host for V8.

```sh
python3 selfhost/wasm-jobs/build.py --pipeline --outline --bundled-host --worker-arrays -o build/tables.wasm
python3 selfhost/wasm-jobs/build.py --pipeline --outline --bundled-host --worker-arrays --v8 -o build/vtables.wasm
python3 selfhost/wasm-jobs/check.py --pipeline --outline --bundled-host --worker-arrays --no-cache \
  build/bin/goosew build/tables.wasm build/vtables.wasm build/tables-checks.json
```

Programs built with these compilers still use the ordinary thread interface
by default. To try the same transfer method for your own program, pass
`--wasm-memory64 --wasm-worker-arrays` when you compile it.

## Parallel body finalization

For programs with at least 32,768 syntax nodes, the pipeline starts copying tables into a private worker while the parent finishes validation. The worker waits for the parent's approval before touching the syntax tree. A second validation pass can rewrite a declaration, such as an empty external symbol. If that pass is needed, the parent discards the old copy. The same applies to a failed check, a checked `checkfree` function or a 5-second timeout. The parent still checks lifetimes and thread globals and only emits a valid program. See `worker_used` in the build statistics to tell whether the worker's result was accepted.

Build with `--pipeline`, then use `--jobs auto` (scales Wasmtime AOT builds to `min(hw, 6)` jobs at 32,768+ nodes; `--v8` stays on `Emit-0` under `auto`) or request explicit `--jobs 3`..`6` on a host reporting at least three threads. Streaming workers run when the emitter has at least 512 user functions to process. See the [higher-concurrency measurements](../../bench/results/2026-12-14/higher-concurrency/README.md) and [`v2026.6-4` reference runs](../../bench/results/2026-12-14/v2026.6-4/README.md).

```sh
python3 selfhost/wasm-jobs/build.py --pipeline --outline --bundled-host --worker-arrays --slim -o build/pipeline.wasm
host/wtime-aot/target/release/goose-wtime-aot --threads 16 --memory-limit-mib 262144 \
  build/pipeline.wasm -- selfhost/main.goose --stdlib stdlib --jobs auto \
  --wasm-memory64 --wasm-max-pages 4194304 -O2 --wasm-stats build/pipeline.json -o build/pipeline-out.wasm
cmp build/aot-out.wasm build/pipeline-out.wasm
```

The [emitter](pipeline.patch) sends a compact module skeleton once to `K = min(jobs, hw) - 2` (up to `4`) work-stealing [streaming workers](finalize.goose) in private Wasm instances, then dispatches 16-function BFS-compacted batches with deferred per-function bounds proving and replays completed bodies in deterministic definition order from a flat POD buffer. `worker_finalized` in the stats reports the count emitted by workers.

This path adds a worker and copies data between instances. It helps when emission keeps the parent waiting. If a queue read times out after five seconds or a worker fails, the parent can retry emission after lifetime checks. A failed launch leaves finalization with the emitter.

## Verification and limits

The launch packet holds an independent copy of the checked arrays. Copying stable IDs preserves links without sharing mutable memory. If the worker traps, needs an unavailable lifetime proof or reports diagnostics, the parent runs the ordinary backend on its fully checked program. A lifetime error prevents output publication. Coroutines and checkfree promises use serial compilation, as do watch sessions, active build caches, region profiles and other targets.

When the compiler attempts a worker, `--wasm-stats` includes `worker_used`. A false value means the parent handled emission. The worker's optimization and backend timings overlap the parent’s checking interval. The parent reports its own node and type counts and includes the launch and join in checking time. Its backend time includes receiving the bytes. Adding worker and parent times would double-count the overlap.

Run the differential checks after building both guests. They compare diagnostics, output bytes, the serial and parallel paths and a rebuild of this compiler with its own worker enabled.

```sh
python3 selfhost/wasm-jobs/check.py build/bin/goosew build/jobs.wasm build/vjobs.wasm build/job-checks.json
```

For the three-job path, also build the V8 guest and run the pipeline checks. They exercise the job and host limits, a partial batch on Wasm32 and a Wasm64 self-build on each engine.

```sh
python3 selfhost/wasm-jobs/build.py --pipeline --v8 -o build/vpipeline.wasm
python3 selfhost/wasm-jobs/check.py --pipeline build/bin/goosew build/pipeline.wasm build/vpipeline.wasm build/pipeline-checks.json
```

[Measured self-builds and tradeoffs](../../bench/results/2026-12-12/typed-workers/README.md)
