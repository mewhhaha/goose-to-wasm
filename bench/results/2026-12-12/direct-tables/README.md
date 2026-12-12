# Direct access to compiler tables on wtime-aot

**Keep the ordinary two-job host for now.** The direct mapping prototype saved 346 MiB of sampled peak memory but took 3.062 s against the regular host's 2.989 s. A simpler implementation that copies each table separately won all eight comparisons on the experimental four-validator workload. It showed no consistent advantage on the two-job build. Both implementations require a custom compiler and runner.

The smaller change worth considering for a future worker interface is separate array delivery. It avoids two large guest copies while retaining the host copy. A more extensive option would be to back only long-lived tables with files and leave scratch storage anonymous. That might reduce kernel overhead, but would require identifying the right regions before the compiler fills them. We did not measure that design.

## What the worker reads

The [optional compiler](../../../../selfhost/wasm-jobs/README.md) normally packs its typed program into one 108,416,880-byte message. A worker copies the contents out into its own growable arrays. The [previous experiment](../cow-jobs/README.md) changed how the host delivered that message. This time the compiler passes flat arrays individually and the host installs their contents at the addresses where the worker will use them.

The emitter receives a **1,741-byte message** and 19 tables. In direct mode 107,132,784 bytes of table data qualify for private mapping. Small tables account for another 1,282,507 bytes. Page edges are copied even in mapped tables. The tiny message alone understates the data involved.

The [extra validators](../lifetime-workers/README.md) each receive a 1,911-byte message and 88 tables. The first validator shares about 49 MiB with the earlier emitter. Each of the next two reuses about 138 MiB of unchanged tables. The parent checks the bytes before reuse because the same address can hold updated program or lifetime data.

- **Stock** uses the original guest's packed message and releases the host buffer on delivery.
- **Copy** bypasses guest packing and unpacking for flat arrays. The host takes a byte copy of each array and writes it directly to the worker's final storage.
- **Snapshot** copies each new large array to a Linux memfd once. The parent and workers map its complete pages privately. Unchanged versions can serve multiple workers.
- **Direct** starts the parent with a sparse file backing its linear memory. Publication changes the complete table pages to private mappings before the parent resumes. Each worker maps those same file offsets privately. Writes by either side have no effect on the other. Changed or overlapping ranges get a fresh snapshot.
- **Huge** adds Linux transparent huge page advice to the direct parent reservation. The kernel decides which pages to promote.

All paths still use host threads and one private memory64 instance per worker. No guest can directly address another guest's live memory. The [generator](tables.goose) only selects flat, fixed-width elements of top-level growable array arguments. The ordinary wire format handles other types, globals and return queues. The worker reserves its normal fixed region, inserts up to 4,095 bytes of padding to align the source and destination page offsets, and keeps its length, capacity and growth state private. The [host](tables.rs) copies tables smaller than 1 MiB. It maps only whole interior pages of larger tables.

## First comparison in one runner

Each guest runs in the same experimental host. The stock guest uses its original imports. The new guest has the same source with a different argument transport, selected through the test-only `thread_tables` import.

| Build | Path | Wall | CPU | Emitter launch | Paired speedup | Peak PSS |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [Two jobs](jobs.json) | Stock | 2.759 s | 7.572 s | 29.0 ms | 1.00× | 1,486 MiB |
| | Copy | 2.797 s | 7.509 s | 16.5 ms | 0.98× | 1,287 MiB |
| | Snapshot | 2.924 s | 7.738 s | 45.1 ms | 0.94× | 1,219 MiB |
| | Direct | 3.084 s | 7.912 s | 4.9 ms | 0.91× | 1,091 MiB |
| [Four validators and emitter](lean.json) | Stock | 3.226 s | 9.241 s | 33.9 ms | 1.00× | 2,202 MiB |
| | Copy | 3.009 s | 8.726 s | 19.4 ms | 1.09× | 1,826 MiB |
| | Snapshot | 3.118 s | 8.723 s | 43.3 ms | 1.03× | 1,397 MiB |
| | Direct | 3.364 s | 8.927 s | 6.1 ms | 0.96× | 1,279 MiB |

Direct launch saved about 24 ms on a two-job build. The parent was already spending less than 1.1% of its wall time on launch, with worker setup overlapping lifetime checking. The direct process incurred about 265,000 minor faults against 189,000 for stock and spent 0.780 s in the kernel against 0.556 s. Mapping the entire parent affects writes throughout compilation. Copy won all four validator rounds here. The machine was under CPU and memory pressure, and one stock validator round spent 127 ms launching the emitter. The next comparison tests both findings.

## Regular host and huge pages

The follow-up uses an independent, unmodified release host as the control. We rejected [two earlier rounds](rejected-scheduling.json) after observing the control in the Linux idle scheduling class while the experimental runner was in the normal class. The harness now runs both binaries under the same basename, checks the regular host copy byte for byte, and samples the scheduling policy and nice value twice per timed process. It changes no scheduler settings. All samples showed the normal class and nice −5. Median background use was 13.4 logical CPUs on two jobs and 13.3 on the larger workload.

| Build | Path | Wall | CPU | Emitter launch | Paired speedup | Peak PSS |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [Two jobs](jobs-paired.json) | Regular | 2.989 s | 7.680 s | 31.5 ms | 1.00× | 1,468 MiB |
| | Copy | 2.845 s | 7.629 s | 17.1 ms | 1.05× | 1,297 MiB |
| | Direct | 3.062 s | 7.925 s | 6.1 ms | 0.98× | 1,122 MiB |
| | Huge | 2.928 s | 7.737 s | 0.6 ms | 1.04× | 1,258 MiB |
| [Four validators and emitter](lean-paired.json) | Regular | 3.473 s | 9.021 s | 30.6 ms | 1.00× | 2,537 MiB |
| | Copy | 3.184 s | 8.779 s | 18.0 ms | 1.08× | 2,098 MiB |
| | Direct | 3.456 s | 8.919 s | 5.3 ms | 1.04× | 1,454 MiB |
| | Huge | 3.371 s | 8.762 s | 0.9 ms | 1.03× | 1,569 MiB |

On two jobs, huge page advice reduced minor faults from about 264,000 to 202,000 and cut median launch time below 1 ms. It won two of four full builds against the regular host and used 136 MiB more than direct mapping without the hint. Copy won three of four but had lost two of four in the first comparison. These small wall-time differences vary with scheduling and load.

With four validators, copy won all four follow-up rounds and cut the median time the parent spent launching validators from 125 to 96 ms. Its paired speedup was 1.08× here and 1.09× in the first comparison. These wins are against the same split guest using packed arguments. The ordinary two-job compiler remains the relevant speed target.

The follow-up also sampled swap PSS and counted the allocated blocks of distinct open table memfds, subtracting resident shared-memory PSS to limit double counting. This is a separate estimate of memory including backing storage. It can miss short-lived allocations and can count swapped file pages twice. No swap was observed in the follow-up samples. Including backing storage left the two-job peaks unchanged. It raised the larger direct and huge estimates to 1,490 and 1,612 MiB respectively.

## Verification and method

The [three isolation tests](isolation.rs) check aligned and unaligned data, out-of-order delivery, changes to both page edges and the interior between publications, writes after the parent releases its handles, and invalid destination lengths and offsets. All passed.

[Ten additional compiler checks](checks.json) matched the native compiler's exit status, diagnostic bytes and output digests. Both experimental guests rejected a full build with a late lifetime error without publishing a file. The two-job guest also passed eight cases including coroutines, proof fallback, embedding a file and compiling a threaded program. [The verification script](verify_tables.py) exercises the direct path. There were no changes to the production compiler, wtime-aot, V8 or the standard Wasm ABI.

A Linux Ryzen 7 7800X3D with 16 logical CPUs ran one process at a time. Each process loads and translates the Wasm compiler, compiles all the sources frozen at `0eed9a5485db7a77426656537a6be75a01aea4b2` at `-O2`, writes a Wasm64 module and exits. No profile, build cache, precompiled machine code, watch session or daemon. Filesystem caches could be warm. Eight host threads were available. The two-job guest uses `--jobs 2` and the validator guest uses `--jobs 8` with three remote validators and one in the parent. The sparse limit is 256 GiB per instance.

All 96 builds in the four accepted comparisons produced the exact 9,889,200-byte native reference output. Each build used the emission worker, and every split build completed 1,892 frames on three remote validators with zero fallbacks.

The [harness](measure.py) rotates order over four timed rounds and separately samples proportional set size (PSS) in two opposite orders, sleeping 20 ms between reads. Values are medians. Paired speedup is the median of the four within-round control time divided by candidate time ratios. CPU includes all threads. The first comparisons had median background activity of 13.2 and 13.1 logical CPUs. Compare within each workload and run. Sampled peaks can miss short spikes. PSS apportions shared pages, excludes swapped pages and can miss file allocations that have no current resident mapping.

## Reproduce

Use the [unprofiled native compiler](../typed-workers/README.md) with SHA-256 `6245300bc079e73595d896f7cb11b6731a1e80f84ebabf828b3a1cd062d18b33`, the release wtime-aot host at `bd2696b8a232b701878d0744009ab373ad4f932e`, Rust 1.99.1 and a fresh `build/direct-tables` directory. From the repository root run

```sh
exp=bench/results/2026-12-12/direct-tables
host=host/wtime-aot/target/release/goose-wtime-aot
python3 -B "$exp/prepare_tables.py" /path/to/goosew "$host"
python3 -B "$exp/verify_tables.py" /path/to/goosew
for guest in jobs lean; do
  python3 -B "$exp/measure.py" "$guest"
  python3 -B "$exp/measure.py" "$guest" --compare "$host"
done
```

[Preparation](prepare_tables.py) stages the compiler, host and wtime revision `58fac262e258579772f3b4535919c4a6e9f5e458` in the build directory. It applies the generator changes only to the compiler that builds the experimental guests. The guests themselves still emit ordinary Wasm. The Linux runner accepts only the four staged modules, requires 4 KiB pages for mapping and uses one invocation per process. The initial runner predates the optional huge page hint. Its source paths also differ from the second build. Results and binary digests go to `build/direct-tables/*-results.json`.
