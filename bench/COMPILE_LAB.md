# Profiling Direct Wasm64 compilation

Use [compile_lab.py](compile_lab.py) to locate a bottleneck, compare the cost of a candidate and measure elapsed time when the host is quiet. See the [Snapshot 97 measurements](results/2026-12-17/v2026.6-8/README.md#compiler-profile) for a worked example. The [lifetime profile](results/2026-12-17/lifetime-profile/README.md) traces repeated body evaluations and array checks inside that phase.

Run from a full checkout on Linux x86-64 with Python 3.11.4 or newer, Git, tar and a [native compiler](../selfhost/README.md#bootstrap). Profiling also needs glibc, a C compiler and GNU nm. Use a fresh results directory for each command. The source checkout and the compiler binary stay untouched.

## Find the slowest work

```sh
python3 bench/compile_lab.py profile --compiler build/bin/goosew \
  --rounds 9 --out build/profile-auto
python3 bench/compile_lab.py profile --compiler build/bin/goosew \
  --jobs 1 --out build/profile-serial
```

Open `profile.html` locally. The report works offline. To inspect a saved file without running the compiler, open [compile_profile.html](compile_profile.html) from your checkout and select a [profile.json](results/2026-12-17/v2026.6-8/profile.json) file. Pick a trace, click a phase and move the slider to estimate a reduction in elapsed time. The default trace is the one closest to the median compiler time. The table ranks phases by estimated savings if each took half as long. The sample table pools the entire run. `profile.json` includes the intervals, compiler hash, source, flags, CPU, background activity, samples and estimates.

The [probe](compile_probe.c) runs only in the profiled subprocess. It observes the compiler’s monotonic clocks, thread creation and completion broadcasts. The [decoder](compile_profile.py) requires exact agreement with the compiler’s parse, type check, lifetime, optimization and emission counters from `--wasm-stats`. Changes to those boundaries may require updating the decoder. The timeline covers parsing through code generation. Process wall time also includes startup, file output, statistics and teardown. Use `bench` for performance claims.

In parallel builds, the type-check counter already includes lifetime analysis and the wait for the backend. The timeline splits out the serial prefix and models the time between launching and joining the worker as the **longer** of the two lanes. A 40 ms lane running alongside a 35 ms lane can save at most 5 ms by itself. Each estimate holds all other durations fixed. Shared work, synchronization and contention may change in a real build. Thread CPU and fault counts cover only the coordinating thread, while process CPU includes all threads.

The probe requests a sample about every millisecond of CPU time on each thread. Samples show where the instruction pointer landed. They include inlined code in the enclosing function and exclude time asleep. The kernel can coalesce ticks. Look for large, repeated shares. During overlap, additional pool threads form a separate group because their owner is ambiguous.

For Goose names the tool rebuilds the pinned bootstrap C in a temporary directory, verifies its hash and checks the compiler’s function IDs against that map. Use the matching compiler checkout for source locations. Stripped builds or a different seed can leave only native symbols or unresolved samples. The mapping uses function declarations, so it cannot identify individual hot statements.

## Compare a change

```sh
python3 bench/compile_lab.py bench --compiler build/baseline/goosew \
  --candidate build/bin/goosew --quick --rounds 4 --out build/counts
python3 bench/compile_lab.py bench --compiler build/baseline/goosew \
  --candidate build/bin/goosew --rounds 12 --wait 300 --out build/paired
```

Both commands run fresh processes without the diagnostic probe or daemon. Omit `--candidate` for a single baseline. One warmup per compiler precedes the timed rounds. The starting compiler alternates across accepted pairs. `bench.json` records each trial, its output hash and the median reduction within pairs. Positive reductions mean lower cost. Hardware instruction counts cover user mode across inherited threads. They are unavailable if Linux denies access to performance counters. No root privileges are required.

* **Quick runs** bypass the load check. Use them to screen changes in instruction counts, minor page faults or peak RSS. Scheduling can dominate elapsed time.
* **Low-contention runs** check aggregate busy time in `/proc/stat` over 350 ms before starting. During each build they subtract the child’s CPU time from system-wide busy time. The cap for either measurement is one eighth of the available logical CPUs, up to two. Both builds must qualify. The report preserves rejected pairs and counts skipped windows. If the time budget expires before the last round starts, the command exits unsuccessfully and omits the summary.

## Set a target

The default input is the frozen [compiler tree at aeb051c](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) with `-O2 --wasm-memory64 --wasm-max-pages 4194304 --target wasm-direct --jobs auto`. All outputs, including warmups, must match the pinned Snapshot 97 Wasm hash. For a different compiler workload, pass `--revision <commit> --expected <sha256>` using a separately verified reference module. The sources must be available to Git. Use the [qualification procedure](../tests/README.md#qualifying-a-change) before accepting a compiler change.

For a 1,000× goal, the upstream time in seconds gives the direct budget in milliseconds. The [Ryzen reference](results/2026-12-17/compiler-pages/ryzen-upstream.json) took 253.043 s, so `profile --goal-ms 253.043` compares the modeled compiler interval to that budget. Allow room for process overhead. Verify the complete build with the load gate and use a separate upstream measurement on the same host and input.
