# Checking recursive calls and generating Wasm in parallel

The portable compiler rebuilt all frozen sources in **0.793 s** on FastCompile and **0.928 s** on the regular wtime-aot host. On FastCompile that is 2.58× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.9× to reach 205 ms. We compared against [`db2dcd4`](https://github.com/mewhhaha/goose-to-wasm/commit/db2dcd46e3da2ebddaa6e200b9ec13ebd5240deb) on the same input and host.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 120 builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.850 | 0.793 | 0.955 | 0.928 |
| Engine translation, ms | 107 | 106 | 206 | 211 |
| Guest execution, ms | 726 | 667 | 716 | 686 |
| Lifetime checks, ms | 436 | 366 | 415 | 367 |
| Time waiting for the worker, ms | 0.0 | 19.3 | 13.6 | 33.9 |
| Worker optimization, ms | 134 | 127 | 125 | 120 |
| Worker emission, ms | 246 | 221 | 252 | 231 |
| CPU seconds | 2.403 | 2.298 | 3.446 | 3.386 |
| User instructions, billions | 23.66 | 22.17 | 27.81 | 26.48 |
| Peak RSS, MiB | 1,108 | 1,105 | 1,233 | 1,231 |
| Background CPUs | 2.80 | 2.67 | 2.35 | 2.56 |

In [ten FastCompile pairs with a wider load window](quick-pairs.json), the median time went from 0.822 to 0.792 s. The new build finished first in 10 pairs. The median paired change was -3.25% for elapsed time, -6.28% for instructions and -3.86% for CPU time.

The [ten regular pairs in that window](stock-pairs.json) went from 0.958 to 0.905 s. Median paired changes were -3.26% for elapsed time, -4.78% for instructions and -3.58% for CPU time.

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -6.90% for elapsed time (19 wins), -7.50% for guest execution and -6.28% for instructions. On the regular engine the median paired changes were -2.50% for elapsed time (17 wins), -3.67% for guest execution and -4.78% for instructions. The median time spent checking lifetimes went from 436 to 366 ms on FastCompile and from 415 to 367 ms on the regular host. This overlaps optimization and Wasm emission. A paired change compares runs in the same round. The table shows separate medians.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 0.0 to 19.3 ms. The times overlap, so the reduction in total elapsed time is smaller than the sum of the individual savings.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure preceded each build in the two ten-pair comparisons. For the two sets of 20 pairs we required at most 2.75 busy CPUs and 4% pressure. We kept every timed run, including those where background load rose during the build.

## Reference runs

In the [first comparison](controls-busy.json), the harness waited up to five seconds per build for a quiet interval. Background load reached a median of 6.06 logical CPUs during three-job FastCompile runs. The medians were 0.918 s for FastCompile and 1.038 s for the regular engine. We repeated all seven configurations with a longer wait of up to 180 seconds before each build. Both series include every timed trial.

The [repeat shown on the charts](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.645 | 0.628–0.712 | 386 | 1.30 |
| Native | 8 | 0.478 | 0.465–0.502 | 599 | 1.58 |
| V8 | 3 | 1.047 | 1.035–1.090 | 1,287 | 1.18 |
| Regular wtime-aot | 3 | 0.890 | 0.873–0.965 | 1,230 | 1.40 |
| FastCompile | 2 | 0.834 | 0.822–0.889 | 1,104 | 1.95 |
| FastCompile | 3 | 0.771 | 0.751–0.796 | 1,106 | 1.54 |
| Prepared wtime-aot | 3 | 0.682 | 0.671–0.714 | 962 | 1.52 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 16% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.810 | 6.63 | 386 | 7.25 |
| Compiler | Native | 2 | 0.808 | 8.02 | 547 | 7.10 |
| Compiler | Native | 4 | 0.652 | 7.86 | 570 | 6.67 |
| Compiler | Native | 8 | 0.629 | 8.17 | 597 | 6.48 |
| Compiler | FastCompile | 1 | 1.399 | 22.12 | 640 | 7.02 |
| Compiler | FastCompile | 2 | 0.966 | 22.14 | 1,104 | 6.62 |
| Compiler | FastCompile | 4 | 0.939 | 22.17 | 1,107 | 6.37 |
| Compiler | FastCompile | 8 | 0.947 | 22.17 | 1,105 | 6.75 |
| Squares | FastCompile before | 1 | 0.168 | 8.26 | 226 | 6.75 |
| Squares | FastCompile now | 1 | 0.160 | 8.27 | 225 | 6.48 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.49 s** (528×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.96 s** (271×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. We kept 3 further trials outside the load window in the raw results. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## What changed

When a function can shorten an array, a caller must account for references into that array. Recursive functions may discover new effects on later visits. Rechecking an entire function to pass one such change back around a cycle cost more than tracking the change itself.

For arrays of fixed-size elements, the checker now collects calls with stable mappings from parameters to their callers. After ordinary reference discovery settles, it propagates only new or extended sets of affected arrays to callers. A self-call can put its function back in the queue. Validation still visits the program in order and checks live references.

This runs on the first attempt for large programs (at least 32,768 syntax nodes) with frozen types, no tracked array indices, no coroutines and no active incremental lifetime cache or watch capture. Variable-size elements keep their original assignment sites. If the checker needs an enclosing call map, discards a signature, finds a new dependency or reports an error, it retries in the original order. This also preserves diagnostic locations.

[Instruction counts](stages.json) use a per-thread retired instruction counter in place of timestamps. Lifetime analysis used 4.97 billion instructions before (`stage11`), 4.43 billion when forwarding entire summaries (`g12base`), 4.03 billion with a queue of changes (`lg12flat`) and 4.03 billion with the final fallback conditions (`work12` and `work13`). The queue handled 67,497 offers on the frozen input, including 15,628 through active recursive calls.

The worker used to inspect recursive callees before finding out if inlining them would exceed its budget. It now checks the cost first for a body it has already optimized. It keeps both the initial and final purity checks for a new callee that fits. During Wasm emission it also reuses the initial scan of a function to skip repeated searches for print calls. The compiler checks the type kind and cached layout before traversing a structure. Taken together, these changes reduced optimization from 2.01 to 1.86 billion instructions and emission from 3.54 to 3.13 billion (`stage11` versus `work13`).

### Why the worker matters

We first changed only the checker. A [20-pair trial](checker/verify.json) lowered median lifetime time from 405 to 344 ms. The main thread then waited 59 ms for the worker, up from 1 ms. The whole build went from 808 to 799 ms, with 11 wins. On [regular wtime-aot](checker/regular.json) guest execution took 1.1% longer per pair at the median. In the wider load window, guest execution was 1.6% faster on [FastCompile](checker/quick-pairs.json) and 2.2% faster on the [regular host](checker/stock-pairs.json). The [remaining controls](checker/) use the same workload. To reproduce this intermediate build, use this revision's `selfhost/checker_lifetimes.goose` with the remaining files at `db2dcd4`.

We kept the queue and worked on the backend at the same time. In the [three-way experiment](combo13.json), the combination finished ahead of the original compiler in 11 of 12 rounds. The median elapsed time was 824 ms versus 867 ms. Extra shortcuts for simple variable names and member accesses lowered instruction counts further but took 835 ms. We omitted these shortcuts and improved the layout checks. The main table above measures the final version.

## Correctness and runtime

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 default comparisons matched. The three conformance suites had no unexpected failures, all 54 native checks passed, and the unit suite ran 250 tests with two skips. The extra ten watch and Wasm checks passed, and upstream Goose v2026.6 checked the sources. The [worker checks](checks.json) rebuilt the portable compiler byte for byte with both V8 and wtime-aot.

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. All [22 outlined Wasm comparisons](outline.json) produced identical modules and expected results. The [harness](../effects/outline.py) runs each identical output once per compiler. Those individual execution times are too short to establish a speed change.

- On [1,856 borrowing cases](borrows.json) from the [previous generator](../holders/borrows.py), the two compilers emitted identical modules for 1,032 programs and identical diagnostics for 824.
- The [recursive generator](cycles.py) covers direct calls, mutual recursion, records, aliased parameters, globals, slices and multiple operations that shorten arrays. The [normal compilers](cycles.json) agreed on all 568 accepted and 1,232 rejected cases. These small inputs normally use the original path. With [the size guard disabled in a diagnostic copy](forced.json), all responses still matched. Of these cases, 1,680 reached the recursive queue. The remainder retried earlier.
- On [60 larger versions](padded.json) with the normal size threshold, all 16 valid modules and all 44 diagnostics matched. A [separate instrumented copy](large-trace.json) confirmed that all 16 valid cases and 41 rejected cases reached the recursive queue.

We also [compared the summaries](summaries.json) of the compiler itself before validation. We matched descendant classes by their structural paths because their numeric IDs depend on discovery order. All 3,143 frame records matched. Of 16,922 shrink and 40 store summaries, 410 initially differed. Each difference was an explicit named global alongside a matching place that already covered every global. After removing that redundancy the two sets matched. The first source location recorded for 4,282 entries changed. That is why a failed check retries using the original traversal before reporting a diagnostic. This comparison checks the measured input and does not prove equivalence for all programs.

## Other trials

The `b12` probes isolated print detection, stored image layouts, ownership and type sizes. The `o12` probes changed the order of the checks for inlining. A separate cache for the purity test saved no more than delaying the test. The `j13` probes moved parts of expression optimization to smaller functions or handled names and members in the caller. Moving all postorder work to its own function raised optimizer instructions by 1.5%.

The [first queue prototype](g12time.json) cut time spent checking lifetimes by 11.4% and elapsed time by 2.0% at the median across 14 pairs. [Two code generation trials](n11time.json) narrowed integer operations and used jump tables. The narrow version took 2.3% longer. The jump table version finished 1.5% sooner but used 0.4% more CPU time and changed emitted code. We kept both out of this change.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `db2dcd4`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Both sides of each pair use the same host binary. Set `DIAGNOSTIC` to the regular Store host built with the [timing patch](../../2026-12-12/shrink-checks/diagnostic.patch) and wtime at `364356f`. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

```bash
export GOOSEW_DAEMON=0
P=bench/results/2026-12-12
mkdir -p "$X/frozen"
git archive aeb051c 'selfhost/*.goose' stdlib native | tar -xf - -C "$X/frozen"
(cd "$X/frozen" && "$NEW" selfhost/main.goose --stdlib stdlib -O2 --jobs 1 \
    --wasm-memory64 --wasm-max-pages 4194304 -o "$X/check.wasm")
python3 -B "$BEFORE/selfhost/wasm-jobs/build.py" --compiler "$OLD" --pipeline --outline --bundled-host -o "$X/base.wasm"
flags=(--pipeline --outline --bundled-host)
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" -o "$X/guest.wasm"
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" --v8 -o "$X/v8.wasm"
python3 -B selfhost/wasm-jobs/check.py --runner "$X/quick" --no-cache "${flags[@]}" \
    "$NEW" "$X/guest.wasm" "$X/v8.wasm" "$X/checks.json"
WAIT=1200 MAX_BUSY=2.75 MAX_PRESSURE=0.04 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/verify.json" 20 base,quick,base.wasm,3 compact,quick,guest.wasm,3
WAIT=1200 MAX_BUSY=2.75 MAX_PRESSURE=0.04 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/regular.json" 20 base,stock,base.wasm,3 compact,stock,guest.wasm,3
for host in quick stock; do
    WAIT=1500 MAX_BUSY=4.5 MAX_PRESSURE=0.075 python3 -B "$P/online-emission/bench.py" \
        "$X" "$X/$host-pairs.json" 10 "base,$host,base.wasm,3" "compact,$host,guest.wasm,3"
done
WAIT=180 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
study=bench/results/2026-12-13/shrink-flow
python3 -B "$study/cycles.py" "$OLD" "$NEW" "$X/cycles.json"
python3 -B "$study/cycles.py" "$OLD" "$NEW" "$X/padded.json" --large
python3 -B bench/results/2026-12-13/holders/borrows.py "$OLD" "$NEW" "$X/borrows.json"
python3 -B bench/results/2026-12-13/effects/outline.py "$OLD" "$NEW" "$DIAGNOSTIC" "$X/outline.json" 24
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs per host and 20 per host in the tighter load window. The reference harness waits up to 180 seconds per build (five seconds in the initial run) and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../../2026-12-12/selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. The single upstream measurement is shared with the [effects comparison](../effects/README.md). We allowed up to 1,500 seconds to collect matches using the same preset load window.

### Inspecting the checker

These optional builds add trace lines and are excluded from the timings. Use a fresh scratch copy for each probe. The summary comparison reads the saved stdout of two builds. Its numbered sets are affected places, value places, contents, references, self pools and relative roots in that order. The trace reports the queue size and the number of offers through recursive calls. The forced variant removes only the minimum input size for the small diagnostic cases.

```bash
study="$PWD/bench/results/2026-12-13/shrink-flow"
for mode in before after trace force; do
    src="$PWD"
    if [ "$mode" = before ]; then src="$BEFORE"; fi
    tree="$X/probe-$mode"
    mkdir -p "$tree/selfhost"
    cp "$src"/selfhost/*.goose "$tree/selfhost/"
    cp -R "$src/selfhost/wasm-jobs" "$tree/selfhost/"
    cp -R "$src/stdlib" "$src/native" "$tree/"
    case "$mode" in
      before|after)
        python3 -B "$study/probe.py" "$tree" summaries
        (cd "$tree" && python3 -B "$tree/selfhost/wasm-jobs/build.py" --compiler "$OLD" \
            --pipeline --bundled-host --outline -o "$tree/diagnostic.wasm")
        (cd "$X/frozen" && "$X/quick" --threads 8 --memory-limit-mib 262144 "$tree/diagnostic.wasm" \
            -- selfhost/main.goose --stdlib stdlib --jobs 3 --wasm-memory64 --wasm-max-pages 4194304 \
            -O2 -o "$tree/check.wasm" > "$X/$mode.log")
        cmp "$tree/check.wasm" "$X/check.wasm"
        ;;
      trace|force)
        python3 -B "$study/probe.py" "$tree" "$mode"
        (cd "$tree" && "$OLD" selfhost/main.goose --stdlib stdlib --target c -O2 --jobs 2 -o prog.c &&
            clang -O0 -w -ffp-contract=off prog.c -pthread -lm -o goosew)
        ;;
    esac
done
python3 -B "$study/summaries.py" "$X/before.log" "$X/after.log"
python3 -B "$study/cycles.py" "$OLD" "$X/probe-trace/goosew" "$X/large-trace.json" --large
python3 -B "$study/cycles.py" "$OLD" "$X/probe-force/goosew" "$X/forced.json"
```
