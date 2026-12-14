# Faster array growth and name lookup in the portable compiler

The portable compiler rebuilt all frozen sources in **0.878 s** on FastCompile and **1.134 s** on the regular wtime-aot host. On FastCompile that is 2.33× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 4.3× to reach 205 ms. The comparison below holds the input and host fixed.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 80 builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.914 | 0.878 | 1.166 | 1.134 |
| Engine translation, ms | 112 | 106 | 227 | 218 |
| Guest execution, ms | 785 | 758 | 914 | 891 |
| Lifetime checks, ms | 484 | 469 | 485 | 466 |
| Worker optimization, ms | 138 | 133 | 131 | 126 |
| Worker emission, ms | 282 | 271 | 439 | 429 |
| CPU seconds | 2.628 | 2.509 | 3.944 | 3.793 |
| User instructions, billions | 26.46 | 25.04 | 30.53 | 29.15 |
| Peak RSS, MiB | 1,125 | 1,115 | 1,263 | 1,247 |
| Background CPUs | 2.17 | 1.99 | 2.54 | 2.63 |

In the [first ten FastCompile pairs](quick-pairs.json), the new compiler retired 5.4% fewer instructions and used 3.8% less CPU, but won only 5 of 10 pairs on elapsed time. The separate medians were 0.947 and 0.939 s and the median paired time rose 0.05%. Background CPU use had medians of 2.87 and 3.19 logical CPUs respectively.

For a more precise comparison we tightened the load window before timing [20 more FastCompile pairs](verify.json). These are the FastCompile columns in the table. Median paired savings were 3.3% (18/20 faster) for elapsed time and 3.2% (18/20 faster) for guest execution. In [ten regular pairs](stock-pairs.json) these were 2.7% (8/10 faster) and 2.2% (7/10 faster). Each percentage compares builds in the same pair. The table shows separate medians. Worker time overlaps the lifetime checks.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure preceded each build in the first two comparisons. For the repeat we required at most 2.75 busy CPUs and 4% pressure. We kept every timed run, including those where background load rose during the build.

## Reference runs

The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.748 | 0.717–0.811 | 394 | 2.38 |
| Native | 8 | 0.599 | 0.553–0.641 | 622 | 2.20 |
| V8 | 3 | 1.232 | 1.187–1.356 | 1,294 | 2.43 |
| Regular wtime-aot | 3 | 1.164 | 1.100–1.214 | 1,246 | 3.38 |
| FastCompile | 2 | 0.933 | 0.919–0.956 | 1,116 | 2.70 |
| FastCompile | 3 | 0.878 | 0.862–0.979 | 1,115 | 2.50 |
| Prepared wtime-aot | 3 | 0.924 | 0.898–0.968 | 972 | 3.07 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 14% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Native compiler check

The eight-job reference was slower than in the [previous report](../../2026-12-12/fields/README.md). To isolate the code change, we ran [12 alternating pairs](native.json) at each job count on the frozen inputs. The [harness](native.py) waited up to five seconds per build for a half-second sample with at most three busy CPUs. It kept every timed run and checked the full output.

| Jobs | Before, s | Now, s | Median paired change | Faster pairs | Instructions | Background CPUs before → now |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.734 | 0.729 | +0.14% | 6/12 | -0.22% | 2.18 → 1.94 |
| 8 | 0.569 | 0.563 | -0.15% | 6/12 | -0.18% | 2.12 → 1.81 |

Both job counts split evenly on elapsed time. The median paired changes were within 0.2% in either direction.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.733 | 7.56 | 394 | 2.47 |
| Compiler | Native | 2 | 0.667 | 8.98 | 556 | 1.96 |
| Compiler | Native | 4 | 0.586 | 8.95 | 586 | 1.30 |
| Compiler | Native | 8 | 0.578 | 9.23 | 623 | 2.86 |
| Compiler | FastCompile | 1 | 1.310 | 24.99 | 651 | 2.74 |
| Compiler | FastCompile | 2 | 0.912 | 25.01 | 1,116 | 2.24 |
| Compiler | FastCompile | 4 | 0.890 | 25.04 | 1,116 | 2.26 |
| Compiler | FastCompile | 8 | 0.924 | 25.04 | 1,114 | 2.35 |
| Squares | FastCompile before | 1 | 0.131 | 9.23 | 239 | 1.98 |
| Squares | FastCompile now | 1 | 0.123 | 8.49 | 229 | 2.00 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **292.65 s**. Native `goosew` produced a portable Wasm64 compiler in **0.59 s** (492×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **1.05 s** (280×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include one upstream run, five initial trials per target, five matched trials per target and 4 outside the preset load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (4.05). The ratios use unrounded times.

## What changed

Both portable compilers used `--wasm-outline` and `--wasm-bundled-host`. The module shrank from 6,196,230 to 6,055,268 bytes. The earlier compiler was built from `4f10139`.

- With `--wasm-outline`, reserving bytes in an open array region skips a second memory-size test. Loading the cursor at the region limit already proves that memory extends beyond the limit. The compiler still checks the cursor against both ends and checks the requested byte count against the remaining capacity before adding it. Opening a region can still grow memory. No region was resized.
- Name lookup now tracks which names might occur in the inner blocks of a function separately from those in the function scope itself. On a miss it can jump straight to that scope or to the enclosing function. A hash collision only adds a lookup. Namespace and reparenting paths keep their conservative fallback.

## What we measured before choosing

The [seven-round array experiment](reserve.json) took 905 ms before the change and 868 ms with just the redundant size test removed (`high`). Other trials altered stack wrap checks (`wrap`), combined bounds checks (`cap`) and tried special cases for constant strides (`win`). We kept the simplest version with a direct proof. The actual capacity and overflow checks remain in place.

The [five-way experiment](selection.json) ran each version ten times. Background load varied, so we followed up with the separate two-way comparisons above. A [diagnostic run](retired.json) counted retired instructions on the calling thread instead of reading the clock. It excludes the concurrent worker from the parent counts.

| Variant | Median, ms | CPU, s | Peak RSS, MiB | Type checking alone, million instructions |
| --- | ---: | ---: | ---: | ---: |
| Previous compiler (`old`, `stage5`) | 933 | 2.640 | 1,125 | 2,812 |
| Array reservation (`high`, `lh5high`) | 887 | 2.505 | 1,114 | 2,770 |
| Reservation and block filter (`desc`, `lh5highdesc`) | 871 | 2.489 | 1,115 | 2,645 |
| Reservation and field cache (`fields`, `lh5hightable`) | 898 | 2.532 | 1,127 | 2,685 |
| All three (`both`, `lh5highdesctable`) | 899 | 2.519 | 1,127 | 2,560 |

The field cache reduced type-checking work but added about 12 MiB and increased median worker handoff time from 24 to 29 ms. We dropped it. During development the checker [compared](cross.txt) all 346,819 name lookups and 78,633 field lookups, including field positions, with the original search. All agreed.

### Other experiments

- [Reusing shrink checks](replay.json) and combining them with simpler effect replay cost 882 and 881 ms against 878 ms for the previous compiler. Savings in lifetime checking did not translate into a faster build.
- [Integer conversions and local expression reuse](integer.json) cut instruction counts on a diagnostic engine, but neither variant reduced CPU time. [Combining those changes with the field cache and scope filter](members.json) took 893 ms, compared with 879 ms for the checker changes alone.
- [Changing stack checks](stack.json) and [sharing global initialization](globals.json) did not establish a repeatable gain. [Overlapping engine translation with execution](deferred.json) lowered the initial wait from 106 to 24 ms on a smaller test module. Execution then took 852 ms instead of 762 ms. This experimental host remains separate.

## Runtime and qualification

The default compiler emitted byte-identical C, Wasm32, Wasm64 and Linux x64 for [nine applications](runtime.json), including sorting and Mandelbrot. We ran each x64 program and verified its result. The ordinary code generator still produces the same files on this sample.

We also measured the changed code path directly. The [runtime harness](outline.py) compared both compilers at `-O2 --wasm-outline` on the same regular wtime-aot Store host with [timing counters](../../2026-12-12/shrink-checks/diagnostic.patch). All [20 cases](outline.json) returned their expected results. Squares and Mandelbrot produced byte-identical Wasm on both widths, so we ran each version once. For the other programs we alternated order on the same logical CPU within each of 24 pairs. The timers cover execution and exclude engine translation.

The [array workload](push.goose) appended three million elements and summed them. It used less CPU in all 48 pairs and retired 23% fewer instructions. Some short programs had higher median times. None had a slowdown in more than 14 of 24 pairs. These checks cover a sample of workloads.

| Program | Wasm | Median CPU before → now, ms | Median paired change | Faster pairs | Instructions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sieve | 32 | 0.452 → 0.428 | -9.87% | 13/24 | -5.98% |
| Sieve | 64 | 0.439 → 0.451 | +3.50% | 11/24 | -4.17% |
| Sudoku | 32 | 3.122 → 3.136 | +0.55% | 10/24 | -0.02% |
| Sudoku | 64 | 3.111 → 3.117 | +0.12% | 12/24 | -0.02% |
| Vm | 32 | 0.202 → 0.216 | +2.39% | 12/24 | -1.68% |
| Vm | 64 | 0.212 → 0.201 | +2.17% | 12/24 | -0.53% |
| Life | 32 | 2.068 → 2.084 | +1.21% | 10/24 | -0.16% |
| Life | 64 | 2.050 → 2.011 | -1.92% | 16/24 | -0.15% |
| Tour | 32 | 0.231 → 0.228 | -2.36% | 14/24 | -1.86% |
| Tour | 64 | 0.229 → 0.227 | +5.10% | 10/24 | -1.59% |
| Maze | 32 | 0.219 → 0.218 | -8.24% | 13/24 | -7.31% |
| Maze | 64 | 0.257 → 0.243 | -1.14% | 13/24 | -6.42% |
| Sorting | 32 | 61.923 → 58.444 | -4.61% | 19/24 | -0.03% |
| Sorting | 64 | 60.282 → 60.749 | +0.75% | 11/24 | -0.03% |
| Push | 32 | 7.269 → 5.922 | -19.89% | 24/24 | -22.95% |
| Push | 64 | 7.071 → 5.673 | -20.66% | 24/24 | -22.95% |

The [worker checks](checks.json) compared results and errors with native compilation. On both wtime-aot and V8 the compiler reproduced its own module byte for byte with 2,926 functions finalized by the third job. The smaller V8 build used a 16 GiB maximum for its own memory. All measured self-builds targeted a 256 GiB maximum.

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 default output comparisons against the previous compiler matched. The default, split-native and Memory64 suites had zero unexpected failures, as did both extra direct Wasm runs with the two optional flags. The native checks passed, the unit suite ran 249 tests with two skips and plain upstream Goose v2026.6 checked the sources.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `4f10139`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Both sides of each pair use the same host binary. Set `DIAGNOSTIC` to the regular Store host built with the timing patch linked above and wtime at `364356f`. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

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
WAIT=1200 MAX_BUSY=2.75 MAX_PRESSURE=0.04 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/verify.json" 20 base,quick,base.wasm,3 compact,quick,guest.wasm,3
python3 -B bench/results/2026-12-13/regions/native.py "$X" "$OLD" "$NEW" 12
WAIT=5 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
python3 -B bench/results/2026-12-13/regions/outline.py "$OLD" "$NEW" "$DIAGNOSTIC" "$X/outline.json" 24
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs per host and 20 in the repeat. The reference harness waits up to five seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../../2026-12-12/selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. For this comparison we allowed up to 1,500 seconds to collect matches using the same preset load window.
