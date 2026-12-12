# A native self-build using Goose threads

The [optional compiler](../../../../selfhost/aot-jobs/README.md) runs lifetime checks alongside Wasm emission and native code generation in one process. It uses ordinary Goose thread isolation, a specialized launch for the typed compiler tables and the existing native compiler pool. The wtime revision remains `2dc65a8`. The library wrapper holds the result until the parent approves it.

## Matched load

The worker won **8 of 8 matched pairs** against the standard compiler. Median build time fell from **1.958 s to 1.598 s**. The median of the individual time reductions was **21.0%**. The median paired speedup was **1.27×**. Dividing the two overall medians gives 1.23×.

![Linux x64 compiler builds with similar background work](../../../charts/aot_overlap.svg)

We used the [same two-way load filter](../aot-overlap/README.md#measurements) as the previous fork comparison after the heavy three-way run. The order alternated after each accepted pair. The one-second precheck allowed up to 13 busy CPUs. Each timed build needed at most 12 other CPUs busy, with at most one CPU difference within a pair. The medians were 10.05 for standard and 9.88 for the worker. We kept [all attempts](matched.json), including the three excluded pairs. The worker won those three as well. This test did not include fork.

The threaded driver used a median 39.981 billion instructions against 41.434 billion for standard. Across the pairs the median reduction was 3.51%. The larger elapsed-time improvement comes from doing the work concurrently. The new executable and library have the same hashes as in the three-way comparison.

## Comparing the three paths under heavier load

The Goose worker finished ahead of the standard compiler in **9 of 12 rounds**. Its median paired speedup was **1.30×** and it retired **3.52% fewer instructions**. It beat the earlier Linux fork prototype in 5 rounds. The run gives no clear evidence of a speed advantage over fork. Its practical advantage is using the existing thread runtime in a single process.

| Median | Standard | Linux fork | Goose worker |
| --- | ---: | ---: | ---: |
| Elapsed time | 6.135 s | 4.871 s | 4.955 s |
| CPU time | 7.100 s | 6.739 s | 6.870 s |
| Retired user instructions | 41.442 billion | 39.953 billion | 39.979 billion |
| Other busy logical CPUs | 14.86 | 14.60 | 14.57 |
| Sampled peak proportional memory | 1,096 MiB | 1,015 MiB | 1,094 MiB |

Load varied sharply. The standard build took 3.179–8.040 s and the Goose worker took 2.956–6.569 s. Speedup is the median of the standard time divided by the worker time within each round. The ratio of the two overall medians is 1.24×. The worker saved instructions in all 12 rounds. Its sampled memory use was close to standard and about 79 MiB above fork. Neither timing nor memory data supports enabling it by default yet.

![Full native self-builds under heavy contention](../../../charts/aot_contention.svg)

The [12 rounds](rounds.json) rotate the starting mode and reverse the order of every second round. Every order occurs twice. All 36 trials count. Each run starts a new native compiler, reads the full frozen input at `aeb051c`, emits Wasm64 and builds a standalone Linux x64 executable through the in-process wtime library. All paths use eight jobs and full `-O2`. None uses PGO, a daemon, an output cache or stored machine code. Filesystem caches could remain warm.

The test machine was a Linux Ryzen 7 7800X3D with 16 logical CPUs. We subtract the build's CPU seconds from system busy CPU seconds and divide by elapsed time to estimate concurrent work. The [earlier fork test](../aot-overlap/README.md) had about nine busy background CPUs. Cross-run differences in elapsed time cannot be attributed to the compiler. Compare the three paths within this run.

Each trace is in milliseconds. In the threaded driver, `send`, `checked` and `used` are relative to the split decision. `optimize`, `wasm` and `aot` are individual durations. The fork driver uses timestamps throughout. CPU time and retired user instructions include descendants. The [separate memory runs](memory.json) sample proportional set size across the process tree about every 20 ms, three times per configuration. Shared pages count proportionally and peaks between samples can be missed.

## Why copy the tables directly

The [first version](pilot.json) used the standard thread launch with all arguments serialized into a packet, a one-job optimizer and Wasm emitter, and seven jobs for native code generation. That launch packed the tables, copied the entire packet to the runtime and unpacked each array into worker storage. The second version passed the array descriptors, waited for the worker to copy their contents directly into its regions, then used the spare jobs for optimization and Wasm emission.

In four exploratory pairs the median Wasm stage fell from **334 ms to 120 ms**. The second version won three pairs. Median [sampled peak memory](pilot-memory.json) fell by about **225 MiB** in two separate rounds. Both changes were made together, so these runs cannot isolate the contribution of either change. The pilot used a private edit to the generated C. The final builder expresses the same transfer in a temporary Goose generator and checks the number of transfers. Only the final binaries appear in the three-way comparison.

To repeat the original strategy, stage the [builder](../../../../selfhost/aot-jobs/build.py) with the bridge patch alone in the private generator, omit the snapshot header and transfer-count assertion, and set `p.jobs = 1` in the emitter. Keep `h.jobs` for the wtime call. The normal builder uses the second strategy.

## Verification

Both experimental paths used their speculative output in every timed and memory run. Every executable matched the reference SHA-256 `7651dd93a2895569d333fc581d4c7bb97331b05ac5e55c6b8ad33b6a09bcc9aa`. We [ran the packaged compiler](checks.json) on the same frozen sources, compared the executable to standard and used it to rebuild the 9,892,635-byte Wasm64 compiler. The result matched the reference byte for byte.

Ten differential cases compare diagnostics, status and output. They cover parse, type and lifetime errors, an embedded file, a rejected host import, a proof-dependent return, a coroutine, a warning, an output collision and a chain of 100 functions. We checked the one-job path, automatic selection for small programs and an old library without the new entry points. The emitted call chain printed 4950. The optional build was tested on Linux x86-64 only. These are targeted checks, separate from the [standard compiler qualification](../wtime-refresh/README.md#verification).

## Remaining work

With matched load the transfer took a median 21 ms. Even eliminating the entire transfer could only close about 3.6% of the remaining 598 ms gap to one second. The next small experiment is to test a size cutoff on more projects, which could avoid launch costs on small explicit-job builds. The larger opportunity lies in wtime. The call to wtime took a median 964 ms at matched load and 3.167 s under heavier contention. Reducing the work of [building the intermediate representation and allocating registers](../wtime-refresh/trace.txt) could benefit all standalone builds. This requires changes to the engine and output comparisons at full optimization. Its speedup is unmeasured.

## Reproduce the comparison

Use Linux x86-64, Python 3.14.10, Clang 23.1.5, Rust 1.99.1 and permission to read Linux user instruction counters. Start in the repository root. Set `WT` to a wtime checkout containing `2dc65a8` and `GW` to the unprofiled `2d16f91` compiler from the [previous experiment](../aot-overlap/README.md#reproduce). The baseline builder stages its own compiler, engine, libraries and frozen source. The hash check assumes the same native ISA.

```bash
D="$PWD/bench/results/2026-12-12/aot-jobs"
B="$PWD/selfhost/aot-jobs"
X="$(mktemp -d "$HOME/goose-jobs.XXXXXXXX")/build"
python3 -B "$D/../aot-overlap/build.py" "$X" "$WT" "$GW"
python3 -B "$B/build.py" --compiler "$GW" -o "$X/thread"
python3 -B "$B/check.py" "$X/stock" "$X/stock.so" "$X/thread/goosew-aot-jobs" \
  "$X/thread/checks.json" --source "$X/frozen"
python3 -B "$D/measure_jobs.py" "$X" "$X/thread/rounds.json" 12 stock fork new
python3 -B "$D/measure_jobs.py" "$X" "$X/thread/memory.json" 3 stock fork new --memory
python3 -B "$D/matched.py" "$X" "$X/thread/matched.json"
```

The last command stops after eight accepted pairs or a 90-second collection window. Check the sample count before comparing medians.
