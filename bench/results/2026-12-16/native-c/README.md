# Default Clang builds, December 16

## Building the compiler

[Three rounds at each level](selfbuild-repeat.json) · [Earlier heavy-load run](selfbuild.json) · [Self-build script](selfbuild.py) · [Other three paths](../../2026-12-14/v2026.6-4/front.json)

We rebuilt the 82,100 lines of Goose in `selfhost/` at `aeb051c`, including its frozen standard library and embedded native headers. All four bars in the opening chart use that input. The [upstream reference](../../2026-12-13/body-checks/front.json) used Goose v2026.6 and Clang 23.1.5. The [December 14 builds](../../2026-12-14/v2026.6-4/README.md#building-from-the-same-source-with-upstream-goose) used the profiled release compiler for Direct Wasm64 and wtime-aot.

The unprofiled compiler from this PR (`c941a32`) generated 61 C files. The default driver reused the runtime and compiled the other 60 files in parallel batches. The opening chart uses the median at `-O2`. Both columns of build times include linking.

| Optimization | Build with runtime cached | Range | Other CPUs busy | Unchanged rebuild |
| --- | ---: | ---: | ---: | ---: |
| `-O0` | **2.12 s** | 1.96–2.20 s | 3.2–5.4 | 0.51 s |
| `-O2` | **12.79 s** | 12.38–13.10 s | 4.1–4.8 | 0.55 s |

The roughly two-second build is reproducible with `-O0`. In the [December 8 split C measurements](../../2026-12-08/compile-speed-campaign/README.md), the smaller compiler took 1.82 s at `-O0` and 10.35 s at `-O2`. The inputs, cache state and background work differ across dates.

We started the first pair after a five-second window averaging 3.9 busy CPUs and 0.6% CPU pressure. The remaining four builds each followed a five-second window with at most six busy CPUs and at most 5% pressure. The order was `-O2` then `-O0`, reversed in the second round. All trials are included. We estimate other busy CPUs by subtracting child CPU time from system busy time over the invocation and dividing by elapsed seconds.

The [earlier run](selfbuild.json) took 47.38 s at `-O2` and 2.19 s for an unchanged rebuild. Other workloads occupied 13.9 logical CPUs during that full build. The new `-O2` binaries matched its SHA-256 exactly. The opening chart retains the separate upstream run (1.8 other CPUs busy) and profiled release runs (0.0–0.5). The speed ratios reflect differences in load and compiler configuration.

We primed the Clang runtime with `squares` and removed its program objects before building the compiler. We also deleted the executable before repeating the build with all objects cached. The driver runs the new compiler with no arguments, so we checked for its usage message and exit code 2. Outside the timer we used each new executable to rebuild the frozen sources with `--jobs 1 -O2 --wasm-memory64 --wasm-max-pages 4194304`. All twelve rebuilt the [reference module](../../2026-12-13/regions/native.py) byte for byte (9,892,635 bytes, SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`). This hash identifies the output of the rebuilt compiler, distinct from the initial module produced directly by the December 14 release.

## Eight example programs

[Interleaved timings](interleaved-repeat.json) · [Cache timings](driver-repeat.json) · [Driver script](driver.py) · [Tool and input hashes](results.json)

With the runtime cached and fresh program code, the default Clang driver took **13.2% less time**, from **198.14 ms** to **171.97 ms**. Upstream took **91.33 ms**. Direct Wasm took **5.18 ms** and standalone x64 through wtime-aot took **12.26 ms**.

The headline comparison rotated the starting program each round and reversed direction on alternate rounds. The PR finished sooner in 43 of 48 paired builds and lowered the median for all eight programs. The one-minute load average went from 10.35 to 10.15 on 16 logical CPUs. The driver used the same worker policy before and after the C changes. Differences in system load and build commands prevent a direct estimate of the speedup from parallelism.

![Default Clang build times by program](../../../charts/clang_default.svg)

### Effect of the object cache

The separate cache comparison ran all three cache states for one example at a time. The one-minute load average went from 10.48 to 8.16.

| Cache at launch | goosew before | goosew after | Upstream Goose v2026.6 |
| --- | ---: | ---: | ---: |
| Empty | 418.24 ms | 420.24 ms | 531.71 ms |
| Runtime only | 193.87 ms | 169.51 ms | 92.42 ms |
| Unchanged rebuild | 25.41 ms | 27.32 ms | 96.78 ms |

The improvement was concentrated in builds with a cached runtime. Empty-cache and unchanged builds each took about 2 ms longer at the median.

Seven programs generated a runtime file, an entry file and one file for the program functions. `sorting` generated four function files. With the runtime cached, this left two or five files available for concurrent compilation.

![Clang build time by cache state](../../../charts/clang_cache.svg)

### Earlier runs under heavy load

In the [original cache comparison](driver.json), load rose from 22.98 to 35.52. With the runtime cached, the PR finished sooner in 36 of 48 trials and had a lower median on seven of eight programs. The median across programs nevertheless rose 2.1% because different programs occupied the middle two positions. The empty-cache median rose 8.1%. This prompted the [first interleaved comparison](interleaved.json), where the runtime-only median fell from 681.19 ms to 525.41 ms (22.9%). The charts use the repeats with more CPU headroom. All four datasets are separate and include every sample.

### Method

We waited for five-second windows averaging 2.78 busy logical CPUs before the interleaved repeat and 4.88 before the cache repeat. The corresponding Linux CPU pressure readings were 0.4% and 0.6%.

We used the same two verified, unprofiled compilers as in the single-CPU experiment below, the same upstream release, Clang, standalone wtime-aot, examples and standard libraries. This time all 16 logical CPUs were available. Each build started a fresh process with `GOOSEW_DAEMON=0` and `-O2`. Each example ran six rounds, one for each ordering of the three Clang pipelines. Wasm and AOT alternated order. The interleaved comparison primed each runtime once with `squares` and removed program objects after every build. The JSON files store wall time in microseconds. The overview takes the median for each program first and then the median across those eight values.

- **Empty cache** starts with a new object cache in a temporary directory for each compiler. The OS page cache can stay warm.
- **Runtime only** keeps the compiled runtime and removes the program objects. We checked the runtime object's modification time to confirm reuse.
- **Unchanged rebuild** removes the executable and keeps the cache. We checked that `goosew` reused every object. Upstream reuses the runtime and compiles the program again.

We invoked the [native driver](../../../../selfhost/driver.goose) with `goosew SOURCE --target c --run --cc clang -O2 -o PROGRAM`. We let it choose the unit count, schedule Clang jobs and link with LLD. Linux inotify reports when the driver removes `PROGRAM.bin.units` after linking, just before it launches the binary. Wall time starts before launching the driver and stops when the observer receives this event. This includes temporary file cleanup and can include scheduling delay before the observer wakes. We then wait for execution and check stdout. The same timing boundary applies to the compiler build above.

Upstream uses `goose build SOURCE --cc clang -O2`. For the two other bars we use `goosew --target wasm-direct` and `goosew --target aot-x64`, with `WTIME_AOT_BIN` selecting the same standalone compiler as the control. These three commands stop at process exit. We execute their native outputs separately. In each pair of suites, the 480 native outputs from the cache comparison and 192 from the interleaved run matched expected stdout. The 96 direct Wasm outputs per pair matched the control hashes.

## Single-CPU comparison

This separate control measures what changed in the emitted C. It uses one translation unit, a cached runtime and CPU 7. It bypasses the normal split driver.

On the eight README examples, median elapsed time for `goosew` plus Clang fell **17.9%**, from **265.05 ms to 217.72 ms**. Upstream Goose v2026.6 plus Clang took **135.74 ms**. The change closed **37%** of the elapsed-time gap. The candidate still took **1.60×** as long as upstream.

The one-minute load average fell from 24.38 to 19.88 on 16 logical CPUs. Compare the paired results here, especially CPU time and instructions. Do not compare the absolute times with December 12. For example, the previous compiler’s `squares` builds took 98–526 ms of wall time. Every trial is included.

![CPU time for the three Clang pipelines](../../../charts/clang_builds.svg)

| Build metric | Before | After | Upstream | Change vs before |
| --- | ---: | ---: | ---: | ---: |
| Wall time | 265.05 ms | 217.72 ms | 135.74 ms | −17.9% |
| CPU time | 245.32 ms | 204.51 ms | 126.84 ms | −16.6% |
| Retired user instructions | 1,323 M | 1,095 M | 497 M | −17.3% |

The candidate won 42 of 48 paired trials on elapsed time, 43 on CPU time and all 48 on instructions. Clang compilation and linking alone dropped from 238.58 to 197.43 ms of CPU time. The largest gain was on `tour`, where the emitter removed 172 of the 388 argument header copies eliminated across the eight programs.

## Runtime tradeoffs

Each of the 192 native executions in the build comparison matched expected output. Short runs were noisy. For example, median CPU time rose from 0.86 to 1.07 ms on `sieve`, while the instruction count changed by less than 0.1%. A [separate runtime check](runtime.json) compiled each C file once with the same flags and runtime object, verified stdout and then alternated 32 runs per binary on CPU 7 with stdout redirected to the null device.

| Program | CPU ms before | CPU ms after | Change in user instructions |
| --- | ---: | ---: | ---: |
| squares | 0.388 | 0.387 | +0.1% |
| sieve | 0.866 | 0.867 | +0.1% |
| sudoku | 2.698 | 2.714 | <0.1% |
| vm | 0.489 | 0.492 | +0.3% |
| life | 1.377 | 1.361 | +3.1% |
| tour | 0.456 | 0.456 | +0.7% |
| maze | 0.577 | 0.573 | +0.3% |
| sorting | 40.025 | 37.051 | <0.1% |

There is a cost to sharing these helpers. The compiler itself, built from the changed C, used **1.5% more instructions** and **1.1% more CPU time** (786.08 to 794.43 ms) compiling the same compiler sources to Wasm64 with one job. All twelve modules were byte-identical. Treat this as a build-time improvement with a small runtime tradeoff. The timings do not establish a general runtime speedup.

## What changed

Every argument to `print` used to copy an array header to a temporary builder, render the argument, copy the header back and check for other views to update. The output buffer belongs to that one call. The C emitter now renders each argument directly into it, in order, and still writes the complete line under the same lock. Formatting into a caller’s array still updates that array after each argument. The [nested print regression](../../../../tests/test_native_c_codegen.py) checks both properties against output observed with upstream Goose v2026.6.

Clang also used to expand the region save and restore loops at every use, including repeated exits from the same scope. Buffer growth and copying repeated across formatters. These three helpers now compile once per C translation unit. Array indexing and push operations keep their inline fast paths.

## Single-CPU measurement method

[Raw samples and tool hashes](results.json) · [Measurement script](measure.py)

The baseline is `802074b` and the candidate is `c941a32`. Both compilers were built without profiling using Clang 23.1.5 and verified by self-compilation. The eight source files are unchanged since the [December 12 comparison](../../2026-12-12/self-compile/README.md#examples-and-runtime). Upstream is the Linux x64 Goose v2026.6 release with its own standard library. The recorded hashes identify both standard libraries, all examples, expected outputs, both compilers, upstream Goose, Clang and wtime-aot.

Each of six rounds starts fresh processes on logical CPU 7 of a Ryzen 7 7800X3D. Adjacent rounds reverse order. Both native C paths link cached runtime objects. Each goosew C sample sums two stages, C emission at `-O2` and Clang compilation and linking at `-O2` with `G_UNITS=1`. Upstream runs `goose build -O2 --cc clang`. The two additional candidate targets time direct Wasm emission and the sum of that emission and standalone wtime-aot x64 compilation. The daemon is disabled. Executions are timed separately. Every executable must match its expected stdout, and each AOT input must match the corresponding direct Wasm module byte for byte.

CPU time sums user and system time from Linux `wait4`, including descendants. The instruction counter inherits into each build and counts user-mode instructions starting at exec. The chart takes each program’s median first and then the median across programs. The JSON records all elapsed times and load at the start and end of the suite. Compare within this run. The December 12 charts reported elapsed time on a less busy machine.

## Experiments

The [first experiment](pilot.json) and [second experiment](print.json) used generated C from an earlier development compiler (SHA-256 `93bcb8624c5f214a44214eab872544d6008b44df42689c0ac363575c2b36a6ea`). Entries are Clang compile and link CPU milliseconds with a warm runtime object, using two alternating rounds on CPU 7 and three on CPU 5 respectively. These experiments edited generated C to estimate the benefit before changing the compiler. Each executable matched the example’s output.

- `marks` shares both watermark loops, `out` shares the byte writer and `print` uses the private print buffer directly. The first experiment also tried sharing the push and append paths. This helped some builds but would put calls in hot array loops. Leaving the decision to ordinary C `inline` (the `i:` variants) was inconsistent.
- `cold` also allowed Clang to optimize cold global initializers. The results varied by program, so the existing initialization policy stays in place.

### Splitting small builds

A [separate scheduling probe](split.json) used the candidate’s generated C with one or two Clang processes, followed by the same link step. Each compiler invocation used `-c -DG_UNITS=N -DG_UNIT=k` on CPU 7 or 6. The measurements exclude Goose emission and include the link. Five rounds alternated order and checked stdout. The generated files matched the final compiler’s C byte for byte. The emitter used here was an interim build of the candidate (SHA-256 `40092e6576ba5e7daf3646514325e46323ba030baa2f29dd751845c692b7b656`).

| Program | One unit, wall ms | Two units, wall ms | One unit, CPU ms | Two units, CPU ms |
| --- | ---: | ---: | ---: | ---: |
| vm | 872.42 | 485.17 | 249.22 | 307.67 |
| life | 863.24 | 723.84 | 284.22 | 329.00 |
| sorting | 965.09 | 746.63 | 578.66 | 593.44 |

The machine was heavily loaded. Two workers got more CPU time concurrently, but they also repeated work. These three programs do not establish a general threshold. The driver’s default split policy is unchanged.

## Where to look next

Sharing three helpers took a small change to the runtime header. The first experiment included shared array push and append paths. The combined changes saved little on `sorting` and increased the median on `squares` compared with the original code. Those paths also run inside hot loops.

A larger experiment would have the emitter select array operations by known layout, so Clang has fewer generic branches to optimize while the common paths stay inline. Start with `sorting`, where the candidate still uses 430 ms of build CPU time against 229 ms upstream. The potential gain is unmeasured. This would require separate checks for array growth, aliasing and runtime speed. The measurements here identify no upstream correctness bug.

## Reproduce

Run these commands from the PR checkout on Linux x86-64 with Clang and LLD 23.1.5, GNU nm, Python 3 and permission to count user-mode instructions. The driver scripts use Linux inotify and pidfd to observe the end of compilation. Set `UPSTREAM` to the unpacked v2026.6 directory and `WTIME_AOT` to the standalone compiler.

```sh
git worktree add --detach build/before 802074b
(cd build/before && python3 scripts/bootstrap.py --verify)
python3 scripts/bootstrap.py --verify
dir=bench/results/2026-12-16/native-c
python3 "$dir/measure.py" build/before/build/bin/goosew build/bin/goosew \
  "$UPSTREAM" "$WTIME_AOT" build/measurements.json
python3 "$dir/driver.py" build/before/build/bin/goosew build/bin/goosew \
  "$UPSTREAM" "$WTIME_AOT" build/driver.json --reference build/measurements.json
python3 "$dir/driver.py" build/before/build/bin/goosew build/bin/goosew \
  "$UPSTREAM" "$WTIME_AOT" build/interleaved.json --reference build/measurements.json --interleave
# Run each level with CPU headroom. Reverse the order in round two.
for round in 1 2 3; do
  levels="2 0"
  if [ "$round" = 2 ]; then levels="0 2"; fi
  for level in $levels; do
    python3 "$dir/selfbuild.py" "-O$level" build/bin/goosew "build/self-$round-O$level.json"
  done
done
python3 bench/readme_charts.py --check
```

## Verification

Both compiler builds reached a fixed point. The qualification script on `c941a32` passed with Clang 23.1.5, Wasmtime 50.0.1 and eight workers. The initial run had timed out on the unoptimized split byte-set workload under contention. Putting the temporary directory inside the checkout also let the missing-host test find the local Wasm runner. The final run used an external temporary directory and the original timeout limits. All three conformance suites finished without retries.

| Check | Result |
| --- | --- |
| Default contracts | 11,717 of 11,719 passed, two known Wasm32 failures |
| Three native program units | 6,940 of 6,940 passed |
| Memory64 contracts | 4,773 of 4,779 passed, six known failures |
| Native runtime | 54 checks passed |
| Unit suite | 251 passed, 12 skipped |
| Additional native C tests | Five passed with Clang and GCC, including nested printing |

The [performance qualification rule](../../../../tests/README.md#qualifying-a-change) calls for an empty difference list. This change to the generated code does not meet that byte-for-byte criterion. The [byte comparison](../../../../tests/output_equivalence.py) reports 2,846 differences against `802074b`. All are C output bytes for 1,423 inputs at two optimization levels. The emitted header and print code change intentionally. Exit status, diagnostics, standard output and emitted Wasm were identical. As a separate check, two successive builds of the candidate compiler agreed on **all 10,730 comparisons**, including generated C.
