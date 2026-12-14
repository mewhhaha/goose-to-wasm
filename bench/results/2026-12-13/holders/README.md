# Checking array lifetimes during a cold compiler rebuild

The portable compiler rebuilt all frozen sources in **0.829 s** on FastCompile and **0.956 s** on the regular wtime-aot host. On FastCompile that is 2.47× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 4.0× to reach 205 ms. We compared against [`966b22e`](https://github.com/mewhhaha/goose-to-wasm/commit/966b22ee36ede5e486cbb68572ebd988cf5df212) on the same input and host.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 120 builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.843 | 0.829 | 0.953 | 0.956 |
| Engine translation, ms | 104 | 104 | 208 | 204 |
| Guest execution, ms | 719 | 707 | 712 | 720 |
| Lifetime checks, ms | 430 | 409 | 424 | 423 |
| Worker optimization, ms | 131 | 132 | 127 | 128 |
| Worker emission, ms | 246 | 242 | 248 | 251 |
| CPU seconds | 2.399 | 2.369 | 3.457 | 3.459 |
| User instructions, billions | 23.92 | 23.66 | 28.03 | 27.81 |
| Peak RSS, MiB | 1,108 | 1,109 | 1,233 | 1,233 |
| Background CPUs | 2.19 | 2.24 | 2.34 | 2.27 |

In [ten FastCompile pairs with a wider load window](quick-pairs.json), the median time went from 0.885 to 0.844 s. The new build finished first in 8 pairs. The median paired change was -5.05% for elapsed time, -1.08% for instructions and -1.58% for CPU time.

The [first ten regular pairs](stock-pairs.json) went from 0.954 to 0.970 s. Elapsed time rose by 1.79% and instruction count fell by 0.79% per pair at the median. To test whether the regression persisted we repeated the regular comparison using the same tighter load window as FastCompile.

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -2.09% for elapsed time (14 wins), -2.11% for guest execution and -1.08% for instructions. On the regular engine the median paired changes were +0.39% for elapsed time (9 wins), +0.80% for guest execution and -0.79% for instructions. The median time spent checking lifetimes went from 430 to 409 ms on FastCompile and from 424 to 423 ms on the regular host. This overlaps optimization and Wasm emission. A paired change compares runs in the same round. The table shows separate medians.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure preceded each build in the two ten-pair comparisons. For the two sets of 20 pairs we required at most 2.75 busy CPUs and 4% pressure. We kept every timed run, including those where background load rose during the build.

## Reference runs

The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.688 | 0.661–0.779 | 390 | 1.46 |
| Native | 8 | 0.525 | 0.504–0.558 | 605 | 1.82 |
| V8 | 3 | 1.140 | 1.119–1.183 | 1,287 | 1.93 |
| Regular wtime-aot | 3 | 0.937 | 0.887–0.969 | 1,234 | 2.11 |
| FastCompile | 2 | 0.864 | 0.844–0.925 | 1,107 | 2.13 |
| FastCompile | 3 | 0.826 | 0.778–0.845 | 1,108 | 2.06 |
| Prepared wtime-aot | 3 | 0.718 | 0.695–0.749 | 966 | 1.53 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 15% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.706 | 7.29 | 390 | 1.70 |
| Compiler | Native | 2 | 0.630 | 8.39 | 546 | 1.20 |
| Compiler | Native | 4 | 0.527 | 8.50 | 577 | 1.59 |
| Compiler | Native | 8 | 0.527 | 8.74 | 605 | 1.82 |
| Compiler | FastCompile | 1 | 1.162 | 23.61 | 642 | 1.20 |
| Compiler | FastCompile | 2 | 0.863 | 23.62 | 1,106 | 1.44 |
| Compiler | FastCompile | 4 | 0.840 | 23.66 | 1,108 | 1.69 |
| Compiler | FastCompile | 8 | 0.813 | 23.66 | 1,108 | 1.68 |
| Squares | FastCompile before | 1 | 0.122 | 8.26 | 225 | 2.19 |
| Squares | FastCompile now | 1 | 0.122 | 8.26 | 226 | 2.31 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.54 s** (486×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.96 s** (272×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. We kept 0 further trials outside the load window in the raw results. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## What changed

When a function can shorten an array, the checker has to establish whether a live reference could point into the removed elements. In a self-build many calls ask that question about the same array.

- A complete answer can cover a second call inside the same activation. The checker verifies the array and element type, the owner, the local and global growth counters, recursion state and intervening effects. It still checks sites with temporary holds, tracked indices, global owners, reusable storage or variable-size elements.
- For one known owner, the checker can use the list of all its reference fields to rule out both a direct reference into the array and an indirect path. If the owner has other stores or a byte view could be involved, the ordinary walk handles it.
- Large validation passes classify each array's element layout once per type. Small incremental passes avoid allocating a table for all types. The common checks still run before the checker finishes with simple names and literals.

The [stage measurements](stages.json) use retired instructions in place of timestamps on each compiler thread. Type checking went from 2.64 to 2.57 billion instructions and lifetime checking from 5.17 to 4.97 billion. Optimization and emission stayed at 2.01 and 3.54 billion respectively. The baseline and final modules are `stage9` and `stage11`.

## Correctness and runtime

The changes affect checking. All 10,721 default output comparisons against the previous compiler were identical. The [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. All [22 outlined Wasm cases](outline.json) also produced byte-identical modules and the expected output. The [harness](../effects/outline.py) runs each identical pair once. Those single timings cannot establish a speed change.

The [generated lifetime cases](borrows.py) exercise calls through multiple functions, live and dead slices, loops, globals, branches, repeated shrinks and references through other records. The two compilers agreed on [all 1,856 cases](borrows.json). Of these, 1,032 emitted identical Wasm64 and 824 reported identical diagnostics with no output.

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All three conformance suites had zero unexpected failures, all 54 native checks passed, and plain Goose v2026.6 checked the sources. The unit suite ran 250 tests and initially skipped 19. After installing the same Rust, wtime and wtime-aot hosts as in the previous comparison, we ran the 17 host-dependent tests separately. All 17 passed. The ten extra watch and Wasm checks passed. The [worker checks](checks.json) reproduced the compiler byte for byte on both V8 and wtime-aot.

## Experiments

- Reuse of a complete answer alone won 11 of [12 initial pairs](sh9time.json), saving 2.3% in median paired time. The `all` variant also specialized the mapping of single targets. It saved 1.47%. Disregard the `validation` timings because that experimental node filter missed assignment checks.
- Combining that change with the field check and layout cache won all [12 pairs](fl10time.json) under `filter` and saved 2.54%. A separate table for previously filtered places saved more instructions but raised peak memory by about 10 MiB and handoff time from 23 to 31 ms. We dropped it. The final version also excludes global owners and recursive local storage from reuse and preserves the effect count.
- [Stack reservations](st8time.json) on an earlier compiler and [smaller initialization routines](sz9time.json) did not consistently save time. Capping automatic inlining at a cost of 12 reduced CPU use but increased worker emission time. The compiler retains its normal inlining policy.
- We tried starting Wasm execution while wtime translated the remaining functions in the same process. The [first scheduling policy](stream9.json) lost every pair on the current module. After [prioritizing entry points and nearby definitions](st10time.json), median translation time before execution fell from 102 to 24 ms. Guest time included the remaining translation, contention with those threads and indirect calls. Even [larger link batches](st11time.json) left guest time 6.5% higher in the fastest variant. These experiments used local engine builds. Neither measured host in the main table uses them.
- We measured the potential reach of more permissive function summaries and different orders for revisiting recursive calls. In the stage data, `mod10` and `st11` are exploratory probes. Some suppress checks solely to estimate a bound. None qualifies as a valid speed result. Relaxing local resize checks alone saved less than 0.1% of lifetime instructions. Assuming every shrink had already been proved safe would still leave about four billion lifetime instructions. This points to reducing repeated analysis across recursive groups as well as improving individual checks.


## Reproduce the self-build

Use the repository revision containing this report and a worktree at `966b22e`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Both sides of each pair use the same host binary. Set `DIAGNOSTIC` to the regular Store host built with the timing patch linked above and wtime at `364356f`. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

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
for host in quick stock; do
    WAIT=1500 MAX_BUSY=4.5 MAX_PRESSURE=0.075 python3 -B "$P/online-emission/bench.py" \
        "$X" "$X/$host-pairs.json" 10 "base,$host,base.wasm,3" "compact,$host,guest.wasm,3"
done
WAIT=1200 MAX_BUSY=2.75 MAX_PRESSURE=0.04 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/regular.json" 20 base,stock,base.wasm,3 compact,stock,guest.wasm,3
WAIT=5 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
python3 -B bench/results/2026-12-13/holders/borrows.py "$OLD" "$NEW" "$X/borrows.json"
python3 -B bench/results/2026-12-13/effects/outline.py "$OLD" "$NEW" "$DIAGNOSTIC" "$X/outline.json" 24
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs per host and 20 per host in the tighter load window. The reference harness waits up to five seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../../2026-12-12/selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. The single upstream measurement is shared with the previous report. We allowed up to 1,500 seconds to collect matches using the same preset load window.
