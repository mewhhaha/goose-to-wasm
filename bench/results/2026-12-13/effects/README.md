# Lifetime checks and short byte writes in a cold compiler rebuild

The portable compiler rebuilt all frozen sources in **0.860 s** on FastCompile and **0.947 s** on the regular wtime-aot host. On FastCompile that is 2.38× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 4.2× to reach 205 ms. We compared against [`63b9660`](https://github.com/mewhhaha/goose-to-wasm/commit/63b966014a0df97399847a12d6d61a291d915d23) on the same input and host.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 80 builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.900 | 0.860 | 1.126 | 0.947 |
| Engine translation, ms | 108 | 107 | 213 | 212 |
| Guest execution, ms | 772 | 738 | 882 | 715 |
| Lifetime checks, ms | 489 | 449 | 478 | 421 |
| Worker optimization, ms | 135 | 133 | 126 | 124 |
| Worker emission, ms | 272 | 247 | 426 | 249 |
| CPU seconds | 2.511 | 2.423 | 3.796 | 3.450 |
| User instructions, billions | 25.04 | 23.92 | 29.15 | 28.03 |
| Peak RSS, MiB | 1,115 | 1,107 | 1,246 | 1,235 |
| Background CPUs | 2.91 | 2.44 | 2.36 | 2.58 |

In [ten FastCompile pairs with a wider load window](quick-pairs.json), the median time went from 0.940 to 0.896 s. The new build finished first in 8 pairs. The median paired change was -3.63% for elapsed time, -4.49% for instructions and -3.64% for CPU time.

The FastCompile columns in the table use [20 pairs](verify.json) with a tighter CPU load window. Median paired changes were -3.86% for elapsed time (18 wins), -5.37% for guest execution and -4.49% for instructions. The [regular engine](stock-pairs.json) had a median paired change of -16.23% (10 wins in ten pairs). On the regular engine the worker’s median emission time fell from 426 to 249 ms. That reduced the parent's median wait at the join from 137 to 7 ms. FastCompile already had a shorter wait. A paired change compares runs in the same round. The table shows separate medians.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure preceded each build in the two ten-pair comparisons. For the 20 pairs we required at most 2.75 busy CPUs and 4% pressure. We kept every timed run, including those where background load rose during the build.

## Reference runs

The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.708 | 0.683–0.786 | 390 | 2.90 |
| Native | 8 | 0.533 | 0.516–0.589 | 604 | 2.27 |
| V8 | 3 | 1.174 | 1.145–1.266 | 1,287 | 2.11 |
| Regular wtime-aot | 3 | 0.936 | 0.919–1.006 | 1,237 | 2.26 |
| FastCompile | 2 | 0.884 | 0.850–0.943 | 1,107 | 2.36 |
| FastCompile | 3 | 0.842 | 0.804–0.879 | 1,107 | 2.35 |
| Prepared wtime-aot | 3 | 0.748 | 0.705–0.776 | 966 | 2.19 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 15% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.691 | 7.42 | 389 | 1.62 |
| Compiler | Native | 2 | 0.640 | 8.50 | 549 | 1.43 |
| Compiler | Native | 4 | 0.520 | 8.63 | 567 | 1.09 |
| Compiler | Native | 8 | 0.516 | 8.88 | 604 | 1.27 |
| Compiler | FastCompile | 1 | 1.158 | 23.87 | 642 | 0.90 |
| Compiler | FastCompile | 2 | 0.859 | 23.88 | 1,106 | 1.49 |
| Compiler | FastCompile | 4 | 0.827 | 23.92 | 1,107 | 1.13 |
| Compiler | FastCompile | 8 | 0.825 | 23.92 | 1,106 | 1.54 |
| Squares | FastCompile before | 1 | 0.125 | 8.49 | 228 | 2.17 |
| Squares | FastCompile now | 1 | 0.122 | 8.26 | 225 | 2.24 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.53 s** (488×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.95 s** (273×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include one fresh upstream run, five initial trials per target and five matched trials per target. Every matched trial fell inside the preset load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

We initially tried to match the [earlier upstream run](../regions/README.md) at 4.05 other busy CPUs. After 31 attempts outside its load window we stopped that comparison and reran upstream on the quieter machine. The [earlier attempts](unmatched.json) are separate from the table.

## What changed

- The lifetime checker recognizes a slice of a grow-only scalar array read through a reference field of a reference parameter. A caller can use it briefly while proving a function safe. The checker treats its origin as unknown and rejects the shortcut when a binding would outlive the temporary. It discards these provisional summaries before the ordinary analysis needs exact references.
- The Wasm emitter appends two or three bytes as a single literal. At `-O2 --wasm-outline`, an eligible byte append evaluates every element first, checks capacity once and writes each byte before publishing the new length.
- For ordinary Memory64 arrays in that mode the compiler folds field offsets into loads. If the index is a simple read, it can calculate the index before loading the header. A call in the index still sees the original bounds. The [evaluation order test](../../../../tests/test_cli_outputs.py) covers both cases.

## How we chose the changes

The [stage counters](stages.json) replace timing reads with retired user instructions on the current thread. The values for the worker and the parent overlap. The parent spent 5.59 billion instructions on lifetime checking before and 5.17 billion after. The worker spent 3.96 billion on emission before and 3.54 billion after. The packaged compiler shrank from 6,055,268 to 5,869,411 bytes.

- In [12 rounds](b6time.json), the borrow checker change alone (`summary`) won 10 pairs and saved 1.67% in median paired time. Replacing the emitter's temporary array with individual byte pushes as well (`combined`) saved 2.75%. Moving the opcode emitter out of line (`small`) saved 1.76%.
- In [14 more rounds](b7time.json), the three candidates each won seven times. Performing a single reservation per short literal (`packed`) reduced emission time but left most builds waiting for the checker. The other candidates used individual pushes, with (`push`) or without (`combined`) the shorter one-byte check.
- With [field offsets and index scheduling](b7htime.json), the packed variant won 13 of 14 rounds and cut median paired elapsed time by 2.76%. The two variants with individual pushes saved 2.35% and 2.34%. We chose the packed version for lower CPU time and instruction count, then shared the length check with ordinary append, restricted offset folding to the exact field type and dropped the separate one-byte push change after measuring a slowdown. The main table measures this final version.
- We also tried preserving volatile registers around [selected calls](eb6cmp.json) in a local build of wtime. This added CPU work. Restricting it to [branches that check memory size](ec6cmp.json) saved less than 0.3% of instructions. Neither change is in the measured host.

## Runtime and qualification

For [912 generated programs](borrow.py), the previous and new compilers agreed on [every diagnostic and output](borrow.json). Of these, 760 failed to compile and 152 produced identical Wasm64. Cases included arrays that can shrink, temporary slices, intermediate assignments and escaping references.

The default compiler emitted byte-identical C, Wasm32, Wasm64 and Linux x64 for [nine applications](runtime.json), including sorting and Mandelbrot. Each x64 program also produced the expected result.

We also [timed outlined Wasm](outline.py) separately. For each changed module we ran 24 pairs on the same logical CPU within a pair, alternating the order. The regular wtime-aot Store host at `364356f` collected [execution counters](../../2026-12-12/shrink-checks/diagnostic.patch) after translation. All [22 cases](outline.json) matched expected results. Nineteen modules were byte-identical, including Game of Life, Sudoku, sorting and Mandelbrot on both widths. They ran once per compiler. The [bytes workload](bytes.goose) alternates a push and a three-byte append, then sums three million indexed reads.

| Program | Bits | Median CPU time, ms | Paired CPU change | Faster | Instruction change |
| --- | ---: | ---: | ---: | ---: | ---: |
| maze | 64 | 0.185 → 0.189 | +1.28% | 12/24 | +0.00% |
| bytes | 32 | 8.663 → 6.924 | -20.02% | 24/24 | -4.67% |
| bytes | 64 | 9.737 → 6.579 | -32.87% | 23/24 | -20.08% |

Maze took less than 0.2 ms per run, so we repeated it [500 times per process](maze.json) with a fresh grid for each repetition. On Wasm64 the new module finished first in 17 of 32 pairs. The median paired CPU change was −0.22%, with no clear difference. Both versions printed the same maze and paths each time.

We rejected a one-byte shortcut that replaced part of the cursor test with a single unsigned comparison. It [sped up self-compilation](single-byte-build.json) but [short runs](single-byte.json) gave mixed readings. In [32 pairs of 25 repetitions](single-byte-repeat.json) per process, Game of Life used 0.27% more CPU on Wasm32 and 0.65% more on Wasm64, despite retiring fewer instructions. In this example the only changed Wasm instructions came from the five one-byte pushes. We restored the original checks.

The [worker checks](checks.json) compared results and errors with native compilation. On both wtime-aot and V8 the compiler reproduced its own module byte for byte with 2,932 functions finalized by the third job. The V8 build used a 16 GiB maximum for its own memory. All measured self-builds targeted a 256 GiB maximum.

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 default output comparisons against the previous compiler matched. The default, split-native and Memory64 suites had zero unexpected failures, as did both extra direct Wasm runs with the two optional flags. The native checks passed, the unit suite ran 250 tests with two skips and plain upstream Goose v2026.6 checked the sources.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `63b9660`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Both sides of each pair use the same host binary. Set `DIAGNOSTIC` to the regular Store host built with the timing patch linked above and wtime at `364356f`. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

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
WAIT=5 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
python3 -B bench/results/2026-12-13/effects/borrow.py "$OLD" "$NEW" "$X/borrow.json"
python3 -B bench/results/2026-12-13/effects/outline.py "$OLD" "$NEW" "$DIAGNOSTIC" "$X/outline.json" 24
python3 -B bench/results/2026-12-13/effects/outline.py "$OLD" "$NEW" "$DIAGNOSTIC" "$X/maze.json" 32 500 maze
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs per host and 20 in the repeat. The reference harness waits up to five seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../../2026-12-12/selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. For this comparison we allowed up to 1,500 seconds to collect matches using the same preset load window.

To reproduce the rejected shortcut, apply [the one-byte change](one-byte.patch) to a separate copy of this revision and bootstrap an unprofiled compiler there. Set `FIRST` to its absolute path. Run the same paired builds with that compiler and the patched guest. Use these commands for the program measurements.

```bash
E=bench/results/2026-12-13/effects
python3 -B "$E/outline.py" "$OLD" "$FIRST" "$DIAGNOSTIC" "$X/single-byte.json" 24
python3 -B "$E/outline.py" "$OLD" "$FIRST" "$DIAGNOSTIC" "$X/single-byte-repeat.json" 32 25
```
