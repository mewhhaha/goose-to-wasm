# Using 32-bit syntax node kinds throughout the compiler

The portable compiler rebuilt all frozen sources in **0.754 s** on FastCompile and **0.896 s** on the regular wtime-aot host. On FastCompile that is 2.71× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.7× to reach 205 ms. We compared against [`13704b1`](https://github.com/mewhhaha/goose-to-wasm/commit/13704b179c53d99d59ee0ff403160dffb50df52b) on the same input and host.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 120 builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.765 | 0.754 | 0.915 | 0.896 |
| Engine translation, ms | 100 | 98 | 201 | 200 |
| Guest execution, ms | 647 | 638 | 678 | 661 |
| Lifetime checks, ms | 343 | 334 | 350 | 331 |
| Time waiting for the worker, ms | 25.2 | 35.5 | 42.2 | 58.6 |
| Worker optimization, ms | 122 | 121 | 118 | 117 |
| Worker emission, ms | 215 | 216 | 221 | 223 |
| CPU seconds | 2.271 | 2.258 | 3.342 | 3.313 |
| User instructions, billions | 22.17 | 21.81 | 26.48 | 26.42 |
| Peak RSS, MiB | 1,105 | 1,107 | 1,230 | 1,233 |
| Background CPUs | 1.11 | 1.04 | 1.53 | 1.47 |

In [ten FastCompile pairs with a wider load window](quick-pairs.json), the median time went from 0.775 to 0.765 s. The new build finished first in 8 pairs. The median paired change was -2.05% for elapsed time, -1.63% for instructions and -1.52% for CPU time.

The [ten regular pairs in that window](stock-pairs.json) went from 0.908 to 0.912 s. Median paired changes were +0.93% for elapsed time, -0.23% for instructions and -0.62% for CPU time.

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -1.57% for elapsed time (13 wins), -1.16% for guest execution and -1.63% for instructions. On the regular engine the median paired changes were -0.56% for elapsed time (13 wins), -1.24% for guest execution and -0.23% for instructions. The median time spent checking lifetimes went from 343 to 334 ms on FastCompile and from 350 to 331 ms on the regular host. This overlaps optimization and Wasm emission. A paired change compares runs in the same round. The table shows separate medians.

The regular engine finished slightly faster in one comparison and slightly slower in the other. We treat its elapsed time as unchanged.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 25.2 to 35.5 ms. The times overlap, so the slower task determines when the compiler can write the result.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure preceded each build in the two ten-pair comparisons. For the two sets of 20 pairs we required at most 2.75 busy CPUs and 4% pressure. We kept every timed run, including those where background load rose during the build.

## Reference runs


The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.646 | 0.611–0.701 | 386 | 2.22 |
| Native | 8 | 0.489 | 0.473–0.542 | 599 | 2.00 |
| V8 | 3 | 1.042 | 1.016–1.099 | 1,285 | 1.98 |
| Regular wtime-aot | 3 | 0.890 | 0.864–0.950 | 1,233 | 2.17 |
| FastCompile | 2 | 0.836 | 0.806–0.873 | 1,106 | 2.31 |
| FastCompile | 3 | 0.771 | 0.761–0.817 | 1,107 | 2.31 |
| Prepared wtime-aot | 3 | 0.678 | 0.670–0.731 | 964 | 2.08 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 17% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.631 | 6.62 | 386 | 1.71 |
| Compiler | Native | 2 | 0.586 | 8.01 | 542 | 1.36 |
| Compiler | Native | 4 | 0.484 | 7.84 | 570 | 1.45 |
| Compiler | Native | 8 | 0.493 | 8.16 | 599 | 1.82 |
| Compiler | FastCompile | 1 | 1.073 | 21.76 | 641 | 1.45 |
| Compiler | FastCompile | 2 | 0.831 | 21.78 | 1,105 | 1.48 |
| Compiler | FastCompile | 4 | 0.784 | 21.81 | 1,108 | 2.31 |
| Compiler | FastCompile | 8 | 0.762 | 21.81 | 1,107 | 1.73 |
| Squares | FastCompile before | 1 | 0.123 | 8.27 | 225 | 2.16 |
| Squares | FastCompile now | 1 | 0.123 | 8.25 | 225 | 2.35 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.49 s** (537×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.95 s** (273×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. We kept one further trial outside the load window in the raw results. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## Which operations changed

A syntax node stores its kind in a signed 32-bit field. The compiler used 64-bit constants for the 63 possible values. In the generated x64 code for the optimizer, several consecutive tests of one field each reloaded it from the stack and widened it before comparing. The constants now have the same type as the field. The syntax tree layout and the set of possible values stay the same.

[Stage counters](stages.json) replace the timer with a per-thread retired instruction counter. From the previous compiler (`stage13`) to this one (`work14`), type checking fell from 2.57 to 2.51 billion instructions, lifetime checking from 4.03 to 3.96 billion, optimization from 1.86 to 1.72 billion and emission from 3.13 to 3.06 billion. The two workers overlap. These measurements do not use elapsed time.

## Output and runtime checks

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 default comparisons matched. The three conformance suites had no unexpected failures, all 54 native checks passed, and the unit suite ran 250 tests with two skips. The extra ten watch and Wasm checks passed, and upstream Goose v2026.6 checked the sources. The [worker checks](checks.json) rebuilt the portable compiler byte for byte with both V8 and wtime-aot.

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. All [22 outlined Wasm comparisons](outline.json) produced identical modules and expected results. The [harness](../effects/outline.py) runs each identical output once per compiler. Those individual execution times are too short to establish a speed change.

On [1,856 borrowing cases](borrows.json) from the [previous generator](../holders/borrows.py), the two compilers emitted identical modules for 1,032 programs and identical diagnostics for 824.

## Other trials

- [Fifteen rounds](tag14time.json) compared the previous compiler, widening the kind once in eleven common functions and changing the constant type. Widening once saved 2.0% at the median within rounds, with 11 wins. Changing the constant type saved 1.6%, with 13 wins and twice the reduction in instructions. We kept the single change to the shared definitions. These preliminary runs preceded the source comment in the final build.
- A [2,048-entry field lookup cache](cache14time.json) reduced type checking instructions further. It won only seven of 14 elapsed time comparisons against the 32-bit version and used 1.1% more CPU time at the paired median.
- Narrowing token constants as well (`e14nodestok`) and splitting expression checking into smaller functions (`x14`) did not improve the instruction counts over changing node constants alone. Bit masks for chains of comparisons (`mask14`) and a simpler frame size check (`frame14`) both changed generated Wasm. They saved less than 1% in the early instruction estimate and were left out.
- Two approaches to revisiting cloned inline bodies (`u15`) saved 2–3% of optimizer instructions. They require separate bookkeeping for subtrees that the optimizer must leave untouched. Neither is used in this build.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `13704b1`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Both sides of each pair use the same host binary. Set `DIAGNOSTIC` to the regular Store host built with the [timing patch](../../2026-12-12/shrink-checks/diagnostic.patch) and wtime at `364356f`. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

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
WAIT=150 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
python3 -B bench/results/2026-12-13/holders/borrows.py "$OLD" "$NEW" "$X/borrows.json"
python3 -B bench/results/2026-12-13/effects/outline.py "$OLD" "$NEW" "$DIAGNOSTIC" "$X/outline.json" 24
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs per host and 20 per host in the tighter load window. The reference harness waits up to 150 seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../../2026-12-12/selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. The single upstream measurement is shared with the [effects comparison](../effects/README.md). We allowed up to 1,500 seconds to collect matches using the same preset load window.
