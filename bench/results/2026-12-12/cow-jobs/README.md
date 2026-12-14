# Does sharing worker arguments speed up a self-build?

**Release the host copy as soon as the worker receives its arguments.** This reduces peak memory with the ordinary wtime-aot host. Neither Linux copy-on-write experiment showed a reliable build-time gain. Both stay here as experiments.

## Regular host

With the stock engine and no measurement hooks, early release saved **97 MiB** on the two-job build and **541 MiB** on the larger workload. Both memory rounds favored early release in each workload. The time differences were inconsistent. The two-job change won one of four paired rounds and the validator change won two. Median background use was 7.2 and 14.1 logical CPUs respectively.

| Guest | Host | Wall | CPU | Paired speedup | Peak PSS |
| --- | --- | ---: | ---: | ---: | ---: |
| [Two jobs](jobs-regular.json) | Before | 2.115 s | 6.674 s | 1.00× | 1,590.9 MiB |
| | Early release | 2.075 s | 6.741 s | 0.99× | 1,493.6 MiB |
| [Four validators and emitter](lean-regular.json) | Before | 5.331 s | 9.117 s | 1.00× | 3,286.6 MiB |
| | Early release | 4.768 s | 9.089 s | 1.05× | 2,745.1 MiB |

All 96 self-builds across the five data files produced identical Wasm. The standard serial compiler, optional two-job policy and V8 host are unchanged.

## Why copy-on-write saved memory

Goose uses host threads. Each worker runs in a fresh Wasm instance with private linear memory. The two-job compiler sends **108,416,880 bytes** to its emitter. It packs the typed program into a message, the host copies the message into a temporary buffer, and the worker receives another copy. The guest then unpacks the arrays into its own working storage. The [four-validator experiment](../lifetime-workers/README.md) also launches three remote validators with **152,616,583 bytes each**. The parent runs the fourth validator.

The initial [six-round probe](first.json) measured about 16 ms to copy the emitter message out of the parent and 18 ms to deliver it. Even removing both transfers entirely would save at most about 1% of that 2.94 s build if both were on the critical path. The probe used a separate runner before adding the direct mode. Its sampled peaks were 1,568 MiB holding the buffer, 1,508 MiB releasing it early and 1,389 MiB using a file snapshot.

We compared four paths in one instrumented runner. All use the same unmodified guest for each workload.

- **Keep** holds the temporary buffer until the worker returns, as in the original host.
- **Drop** releases it right after delivery. This is the change in the regular host.
- **Snapshot** writes the packed bytes once to a Linux memfd. Parent and worker map the complete pages privately, so subsequent writes are independent. Unaligned ends are copied separately.
- **Direct** backs the first GiB of the parent's sparse reservation with a memfd before the guest starts. The guest writes the first message there. At spawn the host switches its complete pages to private mappings in both instances. Later messages reuse scratch space and take a fresh snapshot so workers can still read older versions.

| Guest | Host path | Wall | CPU | Paired speedup vs keep | Peak PSS |
| --- | --- | ---: | ---: | ---: | ---: |
| [Two jobs](jobs.json) | Keep | 2.438 s | 7.120 s | 1.00× | 1,584 MiB |
| | Drop | 2.229 s | 6.855 s | 1.02× | 1,464 MiB |
| | Snapshot | 2.858 s | 7.211 s | 0.94× | 1,398 MiB |
| | Direct | 2.407 s | 7.045 s | 0.99× | 1,373 MiB |
| [Four validators and emitter](lean.json) | Keep | 3.053 s | 8.674 s | 1.00× | 3,317 MiB |
| | Drop | 2.985 s | 8.611 s | 1.00× | 2,766 MiB |
| | Snapshot | 3.379 s | 8.891 s | 0.91× | 2,209 MiB |
| | Direct | 3.439 s | 8.954 s | 0.92× | 2,237 MiB |

On two jobs, direct mapping cut host capture from 15.5 to 3.8 ms and delivery from 17.4 ms to about 0.02 ms. But the parent's full spawn, including packing and capture, went from 29 to 65 ms. Some costs moved earlier and delivery can overlap work in the parent. The worker still has to fault in the pages and unpack the arrays. The one-time snapshot cost 36 ms just to capture. With three more validators, snapshot capture across the four launches took 257 ms and direct took 219 ms. Summed host timers include work on different threads.

A larger redesign could let workers use immutable typed tables in place and keep their mutable state private. That could eliminate packing and unpacking for the largest arrays. It requires compiler layout and lifetime changes, a way to publish the tables safely and a fallback for other engines. The potential gain is unmeasured. The parent alone spent about 1.13 s on lifetime checking in the two-job control, concurrently with emission. The reported 1.54 s checking interval already includes this work and the worker join.

## Measurement and correctness

Linux x86-64, Ryzen 7 7800X3D, 16 logical CPUs. Each run starts a fresh process, translates the guest to machine code, reads the compiler sources frozen at `0eed9a5485db7a77426656537a6be75a01aea4b2`, checks and optimizes them at `-O2`, writes Wasm64 and exits. No profile, build cache, precompiled module, daemon or watch session. Filesystem caches could be warm. The host allows eight threads and 256 GiB of sparse virtual memory per instance. The two-job guest uses `--jobs 2` and the validator guest uses `--jobs 8`.

Tables use medians of four timed rounds with rotating order. Speedup is the median of within-round wall time ratios. CPU includes all process threads. Two separate rounds in opposite order sample Linux proportional set size (PSS) from `smaps_rollup` with 20 ms sleeps between reads. PSS apportions shared pages across mappings. Sampling can miss short peaks. Background activity varied considerably, with medians of 9.4 and 10.8 busy logical CPUs during the two instrumented comparisons. Compare paths within each workload and runner. These timings are separate from the main charts.

The harness checks every byte against the 9,889,200-byte native reference after timing, verifies emission in a worker and checks the split guest completed 1,892 frames on three remote validators with zero fallbacks. [Isolation tests](isolation.rs) exercise aligned and unaligned packets, small copies, parent rewrites before delivery, out-of-order reads, independent worker writes and neighboring bytes. The experimental runner accepts only the two benchmark guests. Its Linux mapping hook assumes 4 KiB pages and one parent per process.

The updated regular host passed the six wtime-aot execution tests and all nine direct Wasm threading tests. As an additional probe, we compiled the [native-only static globals fixture](../../../../tests/fixtures/contracts/static-globals/owning_snapshots.goose) to Wasm at `-O2`. Its line 11 check for identical addresses across global views failed on both the original and updated hosts with wasm32 and memory64. The host buffer change leaves that separate limitation unresolved.

## Reproduce

Use the [same unprofiled native compiler](../typed-workers/README.md) (SHA-256 `6245300bc079e73595d896f7cb11b6731a1e80f84ebabf828b3a1cd062d18b33`). From the repository root with a fresh `build/cow-jobs`, run

```sh
results=bench/results/2026-12-12/cow-jobs
python3 -B "$results/build_host.py" /path/to/goosew
python3 -B "$results/measure.py" jobs
python3 -B "$results/measure.py" lean
```

[The builder](build_host.py) stages the original host at `97c446032dea629dea1ec2c7b85f11251bd14f04` and wtime at `58fac262e258579772f3b4535919c4a6e9f5e458`, runs the isolation tests and builds the experimental host with Rust 1.99.1 in release mode. For the regular comparison, build the original and updated hosts separately with `cargo +1.99.1 build --release --locked --manifest-path host/wtime-aot/Cargo.toml`, then append `--regular /path/to/before /path/to/after` to each measurement command. [The harness](measure.py) writes the run logs and binary digests to `build/cow-jobs/*-results.json`.
