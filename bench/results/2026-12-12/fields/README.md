# Faster field access in the portable compiler

The portable compiler rebuilt all frozen sources in **0.909 s** on FastCompile and **1.170 s** on the regular wtime-aot host. On FastCompile that is 2.25× the speed of the [historical 2.045 s run](../self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 4.4× to reach 205 ms. The comparison below holds the input and host fixed.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 40 builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 1.000 | 0.909 | 1.233 | 1.170 |
| Engine translation, ms | 129 | 122 | 252 | 231 |
| Guest execution, ms | 850 | 767 | 948 | 899 |
| Lifetime checks, ms | 526 | 472 | 486 | 449 |
| Worker optimization, ms | 145 | 135 | 133 | 127 |
| Worker emission, ms | 296 | 282 | 454 | 432 |
| CPU seconds | 2.796 | 2.598 | 4.135 | 3.864 |
| User instructions, billions | 29.74 | 26.46 | 33.68 | 30.53 |
| Peak RSS, MiB | 1,139 | 1,126 | 1,291 | 1,262 |
| Background CPUs | 3.84 | 3.85 | 3.39 | 3.28 |

The [FastCompile pairs](quick-pairs.json) used the same experimental host throughout. Median paired savings were 7.8% (9/10 faster) for elapsed time and 7.7% (9/10 faster) for guest execution. On the [regular host](stock-pairs.json) these were 5.2% (9/10 faster) and 5.2% (9/10 faster). Each percentage is the median of ten individual reductions. The table shows separate medians. Worker time overlaps the lifetime checks.

The [harness](../online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure admitted a trial. It kept the result even if the load changed while the compiler ran.

## Reference runs

The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.709 | 0.696–0.759 | 394 | 2.20 |
| Native | 8 | 0.551 | 0.529–0.581 | 622 | 2.10 |
| V8 | 3 | 1.255 | 1.221–1.689 | 1,309 | 2.29 |
| Regular wtime-aot | 3 | 1.139 | 1.122–1.187 | 1,263 | 2.14 |
| FastCompile | 2 | 0.922 | 0.916–0.977 | 1,126 | 2.09 |
| FastCompile | 3 | 0.909 | 0.871–1.164 | 1,126 | 2.43 |
| Prepared wtime-aot | 3 | 0.922 | 0.901–0.987 | 973 | 2.05 |

On the same portable compiler, FastCompile used 39% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 13% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.736 | 7.58 | 394 | 1.70 |
| Compiler | Native | 2 | 0.641 | 9.00 | 559 | 1.33 |
| Compiler | Native | 4 | 0.566 | 8.97 | 584 | 1.11 |
| Compiler | Native | 8 | 0.564 | 9.25 | 621 | 1.79 |
| Compiler | FastCompile | 1 | 1.305 | 26.42 | 661 | 1.19 |
| Compiler | FastCompile | 2 | 0.948 | 26.43 | 1,126 | 1.72 |
| Compiler | FastCompile | 4 | 0.874 | 26.47 | 1,126 | 1.23 |
| Compiler | FastCompile | 8 | 0.915 | 26.46 | 1,125 | 1.09 |
| Squares | FastCompile before | 1 | 0.138 | 9.97 | 252 | 1.54 |
| Squares | FastCompile now | 1 | 0.129 | 9.23 | 238 | 1.34 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **292.65 s**. Native `goosew` produced a portable Wasm64 compiler in **0.56 s** (524×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **1.02 s** (288×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include one upstream run, five initial trials per target, five matched trials per target and 67 outside the preset load window. As in the [original comparison](../selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (4.05). The ratios use unrounded times.

## What changed

We built both compilers with `--wasm-outline` and `--wasm-bundled-host`. The first had 6,625,921 bytes and the new one has 6,196,230. These settings apply to the compiler itself. The timed builds all used the default Wasm layout for their output.

The compiler used to reserve functions for forwarding array header changes whenever a type could need them. Their presence stopped the compiler from folding field offsets into Wasm loads. It now tries to emit the module without those functions. If an operation actually needs one, the compiler retries with them present. It can also keep up to 16 fields of a local record in Wasm locals when escape and type checks permit it. The default remains four.

## Generated applications and checks

The two compilers emitted identical C, Wasm32, Wasm64 and Linux x64 files for [nine applications](runtime.json), including sorting and Mandelbrot. That gives 36 exact matches. We used the released wtime-aot v0.14.0 CLI for x64 and checked all nine program outputs. The two optional flags remain off when building applications by default. These checks cover the default output paths. An application that opts in can have different code and should measure its own hot paths.

The [worker checks](checks.json) compared results and errors against native compilation. Both V8 and wtime-aot reproduced the wtime-aot input module byte for byte with 2,926 finalized functions. V8 used a smaller maximum memory for the compiler itself.

[Qualification](qualification.json) used a fresh, unprofiled native bootstrap and plain Goose v2026.6 checked the sources. All 10,721 comparisons against `ab9b0c3` matched. The ordinary suite had two known gaps in 11,719 rows and six in 4,779 Memory64 rows. With both options, the two extra runs had the same gaps across 4,779 cases per memory size. All 54 native checks passed. The unit suite ran 249 tests with two skips. We ran the new 16 and 17 field test separately and included it again in the ten tests with both options, covering local records, multiple return values and file watching. No native back end changed. The [previous split-native run](../outlined/qualification.json) is a separate reference.

## How we chose the change

The [instruction counts](all-retired.json) replace the guest's timer with per-thread instruction counters. They are diagnostic, so the numbers below exclude engine translation. The main thread through parsing and type checking, including lifetime checks and worker waits, used 11.216 billion instructions on the earlier compiler. Removing unused forwarding helpers at the four-field limit reduced this to 9.836 billion. The limit of 16 reduced it to 9.602 billion. Extending to 24 saved only another 0.019 billion, with more potential for register spills.

[Eight preliminary trials per variant](scalar-clean.json) gave 1.179 s with the original code, 1.078 s with the four-field version and 1.065 s with 16. Here an experimental compiler built the **old** staged source tree. We also retained the [initial busy-machine screen](scalar-scan.json) and [startup counts](scalar-help.json). The paired timings at the top use the actual revisions.

### Experiments we set aside

- [Deferred machine code generation](stm.json) moved the median time before execution from 144 to 33 ms. The guest then took 1.174 s instead of 1.050 s and the whole run took 1.227 s instead of 1.217 s. The [wait trace](ltest.txt) and [scheduling trials](sched.txt) show how the first two large functions held up the caller.
- The [lifetime traces](lrp.txt) and [mapped effects](lrp2.txt) showed many checks on single array locations. Shortcuts for those cases and reuse of a lookup hash saved at most 1.5% of the main thread instructions in the same screen. We kept the general checks.
- [Combining loads and sign extensions](sf-screen2.txt) in the earlier module with WABT cut main thread instructions by 0.9%. Changing the [register allocator's interval index](measure-occ256.json) saved about 0.7% of engine instructions at startup. Neither change justified the additional complexity.
- Disabling transparent huge pages for just the [compiler process](pf16-page.json) lowered median peak RSS from 1,126 to 886 MiB. The median time rose from 1.549 to 1.848 s in that separate four-pair test. We kept the system policy.

The [experiment sources](experiments.tar.gz) are scratch probes and patches for those earlier measurements. Their paths refer to temporary build trees. Use the commands below for the production comparison.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `ab9b0c3`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Both sides of each pair use the same host binary. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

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
for host in quick stock; do
    WAIT=1500 MAX_BUSY=4.5 MAX_PRESSURE=0.075 python3 -B "$P/online-emission/bench.py" \
        "$X" "$X/$host-pairs.json" 10 "base,$host,base.wasm,3" "compact,$host,guest.wasm,3"
done
WAIT=5 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs. The reference harness waits up to five seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. For this comparison we allowed up to 1,500 seconds to collect matches using the same preset load window.
