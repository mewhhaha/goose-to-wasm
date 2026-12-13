# Faster lifetime checks, inlining and Wasm emission

The portable compiler rebuilt all frozen sources in **0.714 s** on FastCompile and **0.822 s** on the regular wtime-aot host. On FastCompile that is 2.86× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.5× to reach 205 ms. We compared against [`4891287`](https://github.com/mewhhaha/goose-to-wasm/commit/48912878b04e0b906b8a88bbd62b991e722c3470) on the same input. Each pair used the same runner, input sources and compiler flags.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 80 paired builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.734 | 0.714 | 0.843 | 0.822 |
| Engine translation, ms | 107 | 102 | 214 | 211 |
| Guest execution, ms | 608 | 593 | 601 | 586 |
| Parsing, ms | 47.1 | 46.0 | 44.4 | 43.6 |
| Type checking before validation, ms | 180.8 | 179.0 | 181.7 | 178.3 |
| Worker handoff, ms | 11.1 | 11.3 | 10.7 | 10.5 |
| Lifetime checks, ms | 353 | 332 | 345 | 318 |
| Time waiting for the worker, ms | 7.3 | 16.6 | 10.1 | 25.8 |
| Worker optimization, ms | 128 | 128 | 121 | 117 |
| Worker emission, ms | 222 | 212 | 224 | 216 |
| CPU seconds | 2.246 | 2.210 | 3.333 | 3.293 |
| User instructions, billions | 21.46 | 20.94 | 26.16 | 25.67 |
| Peak RSS, MiB | 903 | 922 | 1,038 | 1,058 |
| Background CPUs | 2.38 | 2.24 | 2.86 | 2.69 |

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -2.81% for elapsed time (15 wins), -2.34% for guest execution and -2.42% for instructions. On the regular engine those changes were -1.44% (14 wins), -2.50% and -1.87%. A paired change compares runs in the same round. The table shows separate medians.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 7.3 to 16.6 ms. The times overlap, so the slower task determines when the compiler can write the result.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 3.45 busy logical CPUs and at most 5.2% CPU pressure preceded each build. We kept every timed run, including those where background load rose during the build.

## Reference runs


The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.619 | 0.590–0.659 | 390 | 1.45 |
| Native | 8 | 0.466 | 0.449–0.495 | 582 | 1.57 |
| V8 | 3 | 0.973 | 0.940–1.019 | 1,114 | 1.28 |
| Regular wtime-aot | 3 | 0.811 | 0.799–0.830 | 1,058 | 1.41 |
| FastCompile | 2 | 0.772 | 0.759–0.797 | 920 | 1.42 |
| FastCompile | 3 | 0.705 | 0.684–0.711 | 922 | 1.55 |
| Prepared wtime-aot | 3 | 0.602 | 0.587–0.610 | 794 | 1.35 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 18% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.689 | 6.17 | 390 | 4.34 |
| Compiler | Native | 2 | 0.644 | 7.52 | 536 | 4.85 |
| Compiler | Native | 4 | 0.497 | 7.42 | 555 | 3.56 |
| Compiler | Native | 8 | 0.482 | 7.70 | 586 | 2.82 |
| Compiler | FastCompile | 1 | 1.178 | 20.90 | 646 | 4.92 |
| Compiler | FastCompile | 2 | 0.853 | 20.91 | 921 | 4.35 |
| Compiler | FastCompile | 4 | 0.771 | 20.94 | 922 | 4.14 |
| Compiler | FastCompile | 8 | 0.725 | 20.94 | 921 | 3.44 |
| Squares | FastCompile before | 1 | 0.141 | 8.34 | 223 | 4.13 |
| Squares | FastCompile now | 1 | 0.137 | 8.36 | 232 | 3.82 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.46 s** (563×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.91 s** (285×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. The raw data also includes all runs outside the load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

### Same-session native comparison

The x64 median from the [previous session](../names/README.md#building-from-the-same-source-with-upstream-goose) was 0.858 s. Median background CPU use during those builds was 0.53 logical CPUs, compared with 2.22 here. To compare the compiler changes directly, we [alternated both compilers](native-pairs.json) in the same session. All 48 builds matched the corresponding output above, including the final x64 executable.

| Target | Before, s | Now, s | Paired change | Wins | Before, CPU s | Now, CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 | 0.515 | 0.518 | +1.89% | 5/12 | 1.102 | 1.110 |
| Native x64 via wtime-aot | 0.973 | 0.968 | -0.74% | 6/12 | 4.419 | 4.375 |

The same-session pairs show a small slowdown for direct Wasm64 and a small gain for x64. With five and six wins respectively, neither shows a consistent timing change.

Run [native-pairs.py](native-pairs.py) under the frozen source directory, with scratch space in its parent. Pass absolute paths to the old and new native compilers, the standalone wtime-aot executable, [measure.py](../../2026-12-12/selfhost-speed/measure.py), and the output JSON. As in the comparison above, set `TMPDIR` and `GOOSE_HOME` to empty directories.

## Where the compiler saved work

The lifetime checker now makes one list of globals that could still hold references, then checks each array shrink against that list. When looking ahead for a return or break, it remembers the next exit in the current block and the last statement that can bypass that exit. It still checks pending deferred operations and recursive calls.

A small table records the types a reference can reach through other fields. This can rule out a conflict before walking individual references. The full check still runs when the types could overlap, when a stored byte view could alias the array, or when the table fills up. These tables belong to one analysis.

While inlining, the optimizer links the new child list as it copies the function. It fixes jump targets as it remaps copied expressions when it has enough information. Other calls keep the separate pass. Wasm emission reuses answers about primitive types, skips constructing unused result lists and remembers recently emitted data. A byte comparison still confirms each match.

[Instruction samples](stages.json) use a diagnostic host that counts retired user instructions on the calling thread in place of timestamps. The elapsed times above use normal clocks. The samples compare the earlier compiler (`stage29g`) with this one (`stage37g`). They exclude the work of other threads, including the thread that finishes functions.

| Stage | Before, billions | Now, billions |
| --- | ---: | ---: |
| Lifetime checks | 3.892 | 3.623 |
| Optimizer | 1.680 | 1.618 |
| Wasm emission | 2.943 | 2.747 |

### Experiments we left out

- [Faster recursive checks alone](screen30.json) reduced lifetime work but increased the wait for code generation. Splitting emission across another worker needed an additional copy of the compiler state. The extra memory and time outweighed the benefit on this machine.
- [Combining the changes](screen31.json) gave little reason to keep the more complex shortcut for recursive functions. We retained the original analysis for recursive cycles.
- [Further trials](screen36.json) included a more aggressive version of inlining and a prototype of faster type checking. The latter rejected two valid programs with optional references. We excluded it. These short trials informed the design and do not enter the reported medians.

## Output and runtime checks

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 output comparisons matched. The three conformance suites had no unexpected failures, all 54 native checks passed, and upstream Goose v2026.6 checked the sources. The unit test report was `Ran 251 tests in 135.467s OK (skipped=1)`. The additional watch, Wasm and thread tests passed.

We also checked 4,628 generated programs covering [direct references](borrow.json), [references held across calls](borrows.json), [recursive cycles](cycles.json) and [larger inputs](padded.json). Both compilers agreed on each exit status and diagnostic.

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. The engine versions and optimization settings were fixed throughout the paired measurements.

The [worker checks](checks.json) rebuilt the portable compiler byte for byte with V8 and wtime-aot, including tests for rejected declarations, empty external symbols, checked functions and valid input above the launch threshold. The [ordinary packet checks](packet-checks.json) repeated the comparison without the separate array transfer.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `4891287`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Use each runner unchanged for both compilers. Set `CLI` to the standalone wtime-aot v0.14.0 executable. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

```bash
export GOOSEW_DAEMON=0
P=bench/results/2026-12-12
Q=bench/results/2026-12-13
mkdir -p "$X/frozen"
git archive aeb051c 'selfhost/*.goose' stdlib native | tar -xf - -C "$X/frozen"
(cd "$X/frozen" && "$NEW" selfhost/main.goose --stdlib stdlib -O2 --jobs 1 \
    --wasm-memory64 --wasm-max-pages 4194304 -o "$X/check.wasm")
python3 -B "$BEFORE/selfhost/wasm-jobs/build.py" --compiler "$OLD" --pipeline --outline --bundled-host --worker-arrays -o "$X/base.wasm"
flags=(--pipeline --outline --bundled-host)
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" -o "$X/packet.wasm"
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" --v8 -o "$X/v8packet.wasm"
python3 -B selfhost/wasm-jobs/check.py --runner "$X/stock" --no-cache "${flags[@]}" \
    "$NEW" "$X/packet.wasm" "$X/v8packet.wasm" "$X/packet-checks.json"
flags+=(--worker-arrays)
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" -o "$X/guest.wasm"
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" --v8 -o "$X/v8.wasm"
python3 -B selfhost/wasm-jobs/check.py --runner "$X/quick" --no-cache "${flags[@]}" \
    "$NEW" "$X/guest.wasm" "$X/v8.wasm" "$X/checks.json"
WAIT=3300 MAX_BUSY=3.45 MAX_PRESSURE=0.052 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/verify.json" 20 base,quick,base.wasm,3 compact,quick,guest.wasm,3
WAIT=3300 MAX_BUSY=3.45 MAX_PRESSURE=0.052 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/regular.json" 20 base,stock,base.wasm,3 compact,stock,guest.wasm,3
WAIT=900 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
python3 -B "$Q/effects/borrow.py" "$OLD" "$NEW" "$X/borrow.json"
python3 -B "$Q/holders/borrows.py" "$OLD" "$NEW" "$X/borrows.json"
python3 -B "$Q/shrink-flow/cycles.py" "$OLD" "$NEW" "$X/cycles.json"
python3 -B "$Q/shrink-flow/cycles.py" "$OLD" "$NEW" "$X/padded.json" --large
```

The [matched-build procedure](../../2026-12-12/selfhost-speed/README.md#matching-background-work) describes the separate comparison with upstream.
