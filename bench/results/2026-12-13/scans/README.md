# Fewer repeated walks in the compiler

The portable compiler rebuilt all frozen sources in **0.668 s** on FastCompile and **0.802 s** on the regular wtime-aot host. On FastCompile that is 3.06× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.3× to reach 205 ms. We compared against [`24f8293`](https://github.com/mewhhaha/goose-to-wasm/commit/24f82932c63a609e0dd6f9e5a9e987f9ca6c7e24) on the same input. Each pair used the same runner, input sources and compiler flags.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 80 paired builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.680 | 0.668 | 0.805 | 0.802 |
| Engine translation, ms | 104 | 104 | 211 | 215 |
| Guest execution, ms | 560 | 548 | 565 | 558 |
| Parsing, ms | 46.0 | 43.9 | 43.9 | 42.7 |
| Type checking before validation, ms | 149.3 | 146.3 | 153.1 | 151.3 |
| Worker handoff, ms | 11.0 | 10.6 | 10.7 | 10.4 |
| Lifetime checks, ms | 318 | 313 | 310 | 324 |
| Time waiting for the worker, ms | 26.0 | 19.6 | 28.0 | 21.9 |
| Worker optimization, ms | 122 | 120 | 119 | 116 |
| Worker emission, ms | 209 | 204 | 216 | 215 |
| CPU seconds | 2.189 | 2.165 | 3.251 | 3.264 |
| User instructions, billions | 20.51 | 20.28 | 25.29 | 25.10 |
| Peak RSS, MiB | 922 | 922 | 1,053 | 1,057 |
| Background CPUs | 2.16 | 2.14 | 2.37 | 2.57 |

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -2.51% for elapsed time (16 wins), -3.10% for guest execution and -1.10% for instructions. On the regular engine those changes were -1.36% (12 wins), -1.75% and -0.74%. A paired change compares runs in the same round. The table shows separate medians.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 26.0 to 19.6 ms. The times overlap, so the slower task determines when the compiler can write the result.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 3.45 busy logical CPUs and at most 5.2% CPU pressure preceded each build. We kept every timed run, including those where background load rose during the build.

## Reference runs


The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.587 | 0.559–0.615 | 390 | 1.91 |
| Native | 8 | 0.451 | 0.420–0.486 | 584 | 2.07 |
| V8 | 3 | 1.005 | 0.943–1.069 | 1,072 | 2.96 |
| Regular wtime-aot | 3 | 0.774 | 0.757–0.790 | 1,058 | 1.85 |
| FastCompile | 2 | 0.725 | 0.707–0.759 | 921 | 1.84 |
| FastCompile | 3 | 0.663 | 0.647–0.686 | 923 | 1.61 |
| Prepared wtime-aot | 3 | 0.555 | 0.549–0.603 | 794 | 1.60 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 19% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.634 | 5.76 | 390 | 4.09 |
| Compiler | Native | 2 | 0.543 | 7.11 | 536 | 3.07 |
| Compiler | Native | 4 | 0.475 | 7.01 | 557 | 2.66 |
| Compiler | Native | 8 | 0.462 | 7.30 | 584 | 2.82 |
| Compiler | FastCompile | 1 | 1.017 | 20.24 | 659 | 2.95 |
| Compiler | FastCompile | 2 | 0.757 | 20.25 | 921 | 3.26 |
| Compiler | FastCompile | 4 | 0.685 | 20.28 | 922 | 2.89 |
| Compiler | FastCompile | 8 | 0.699 | 20.28 | 923 | 3.41 |
| Squares | FastCompile before | 1 | 0.118 | 8.38 | 230 | 1.33 |
| Squares | FastCompile now | 1 | 0.119 | 8.39 | 231 | 1.47 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.47 s** (560×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.92 s** (282×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. The raw data also includes all runs outside the load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## Reducing repeated work

The lexer hashes long identifiers as it reads them. It uses the first eight bytes already in hand as the hash seed. It still compares candidate spellings byte for byte.

An assigned local in the current function can go straight from its entry in the active name table to the checks on its type and ownership. Captures, narrowings, linear uses and names in default arguments keep the full lookup. When inlining a function, the optimizer now updates symbol references in the order it copied the nodes. If that order would miss a reference or visit an extra one, the optimizer walks the tree as before.

The Wasm backend handles names and integer literals without entering the full expression dispatcher. It checks which expressions need a region before inspecting their types.

### Where instructions fell

[Diagnostic counts](stages.json) are millions of user instructions on the thread doing each stage. The worker overlaps with lifetime checking. The timers for the wall measurements use ordinary clocks.

| Stage | Before | Now |
| --- | ---: | ---: |
| Parsing | 744 | 729 |
| Checking types | 1774 | 1711 |
| Checking lifetimes | 3623 | 3623 |
| Worker optimization | 1618 | 1557 |
| Worker emission | 2747 | 2657 |

The two columns correspond to `stage45g` and `stage78g`. Every build produced the same 9,892,635 bytes of Wasm64. Jobs run concurrently, so adding their times would double-count some of the work.

### Other approaches

We tried [buffering tokens](buffer.diff) in groups of 32. We timed four versions in nine rounds per host. The last three include the same changes to local checks, inlining and emission. Times are medians in milliseconds.

| Compiler | Regular parse | FastCompile parse | Regular total | FastCompile total |
| --- | ---: | ---: | ---: | ---: |
| Previous compiler | 43.5 | 46.0 | 813.3 | 692.6 |
| Previous lexer | 43.7 | 46.4 | 789.7 | 679.2 |
| Hash during scan | 41.9 | 43.9 | 793.7 | 660.6 |
| Hash and buffer | 51.3 | 44.6 | 797.4 | 665.4 |

Buffering made parsing slower on the [regular host](lexer-regular.json). We kept only the hashing change. The [FastCompile measurements](lexer-fast.json) use the same four modules. These nine rounds are separate from the final comparison above.

- Raising the general inlining budget to 128 nodes grew the portable compiler from 5.93 to 8.41 MB. The largest reduction in instructions on the main thread was only 1%. A budget of zero reduced the module to 5.39 MB and increased frontend work.
- Recording a copy of every link in a function body for repeated inlining added more work checking those links than it saved during cloning. The single scan above needs no saved template.
- An [experimental change](guard.diff) remembered the highest stack address previously checked in each instance with a growable memory and fixed regions. Across [14 paired compiler runs](guard.json) the median paired difference was 0.07% faster. It also changed code for programs built with `--wasm-outline`. We dropped this change. The two diagnostic modules `stage62noguard` and `stage62g` use the same experimental sources built without and with the change. These measurements are separate from the final compiler comparison.
- [Eleven runtime tests](outlined.json) compared the previous compiler with that experiment on the same regular wtime-aot host. Sudoku and Life initially used 0.63% and 2.92% more CPU time. In [26 longer pairs](repeat.json) running each program 23 times per process, the increases were 1.08% and 0.39%. In [48 further pairs](long.json) with 53 repetitions per process, Sudoku took 0.05% less and Life 0.55% more CPU time. Both programs produced the expected output throughout.

The [extra comparisons](extra.json) cover 12,472 upstream emissions and 881 [spelling and scope cases](../names/spellings.py). There were no differences. Another [2,440 argument checks](arguments.json) used the same [generator](../arguments/arguments.py) as the previous run. Both compilers accepted 1,152 inputs and rejected 1,288, with identical diagnostics and output bytes.


## Output and runtime checks

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 output comparisons matched. The three conformance suites had no unexpected failures, all 54 native checks passed, and upstream Goose v2026.6 checked the sources. The unit test report was `Ran 251 tests in 129.459s OK (skipped=1)`. The additional watch, Wasm and thread tests passed.

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. The engine versions and optimization settings were fixed throughout the paired measurements. With optional outlining, all [eleven tested programs](outlined-final.json) also had byte-identical Wasm64 and x64 code on the same host.

The [worker checks](checks.json) rebuilt the portable compiler byte for byte with V8 and wtime-aot, including tests for rejected declarations, empty external symbols, checked functions and valid input above the launch threshold. The [ordinary packet checks](packet-checks.json) repeated the comparison without the separate array transfer.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `24f8293`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Use each runner unchanged for both compilers. Set `CLI` to the standalone wtime-aot v0.14.0 executable. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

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
python3 -B "$Q/arguments/arguments.py" "$OLD" "$NEW" stdlib "$X/arguments.json"
python3 -B "$Q/names/spellings.py" "$OLD" "$NEW" stdlib
python3 -B tests/output_equivalence.py --baseline "$OLD" --candidate "$NEW" \
    --output-dir "$X/more" --selfhost '' --emit-upstream --filter upstream: --jobs 3
```

The [matched-build procedure](../../2026-12-12/selfhost-speed/README.md#matching-background-work) describes the separate comparison with upstream.


To compare the lexers, set `SRC` to a separate clean worktree of this revision. The following commands build the common changes with each lexer. They use the checked compiler from this revision. The original measurements used the unprofiled compiler from the buffered tree to build these three modules. Compare their hashes with [the recorded hashes](stages.json).

```bash
flags=(--pipeline --outline --bundled-host --worker-arrays)
cp "$X/base.wasm" "$X/stage45g.wasm"
cp "$BEFORE"/selfhost/{model,lexer}.goose "$SRC/selfhost/"
python3 -B "$SRC/selfhost/wasm-jobs/build.py" --compiler "$NEW" "${flags[@]}" -o "$X/plain74.wasm"
cp selfhost/{model,lexer}.goose "$SRC/selfhost/"
sed -i '/Hash the remaining bytes while scanning/,+1d' "$SRC/selfhost/lexer.goose"
python3 -B "$SRC/selfhost/wasm-jobs/build.py" --compiler "$NEW" "${flags[@]}" -o "$X/hash74.wasm"
cp selfhost/lexer.goose "$SRC/selfhost/"
patch -d "$SRC" -p1 --fuzz=0 < "$Q/scans/buffer.diff"
python3 -B "$SRC/selfhost/wasm-jobs/build.py" --compiler "$NEW" "${flags[@]}" -o "$X/stage68g.wasm"
for host in quick stock
do
    WAIT=3100 MAX_BUSY=2.65 MAX_PRESSURE=0.034 python3 -B "$P/online-emission/bench.py" \
        "$X" "$X/lexer-$host.json" 9 base,$host,stage45g.wasm,3 plain,$host,plain74.wasm,3 \
        hash,$host,hash74.wasm,3 buf,$host,stage68g.wasm,3
done
```

To reproduce the rejected stack experiment, apply [guard.diff](guard.diff) to the buffered tree above, then bootstrap it and set `TRIAL` to that native compiler. Run the jobs builder from the trial tree, first with `OLD` and then with `TRIAL`. Set `DIAG` to the regular v0.14.0 runner built with the [diagnostic patch](../validation/diagnostic.patch) and set `SRC` to the trial worktree.

```bash
flags=(--pipeline --outline --bundled-host --worker-arrays)
python3 -B "$SRC/selfhost/wasm-jobs/build.py" --compiler "$OLD" "${flags[@]}" -o "$X/without.wasm"
python3 -B "$SRC/selfhost/wasm-jobs/build.py" --compiler "$TRIAL" "${flags[@]}" -o "$X/with.wasm"
WAIT=2800 MAX_BUSY=2.6 MAX_PRESSURE=0.034 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/guard.json" 14 before,quick,without.wasm,3 after,quick,with.wasm,3
probe="$Q/scans/outlined.py"
python3 -B "$probe" "$OLD" "$NEW" "$DIAG" "$X/outlined-final.json" 1 1
python3 -B "$probe" "$OLD" "$TRIAL" "$DIAG" "$X/outlined.json" 18 1
python3 -B "$probe" "$OLD" "$TRIAL" "$DIAG" "$X/repeat.json" 26 23 life sudoku
python3 -B "$probe" "$OLD" "$TRIAL" "$DIAG" "$X/long.json" 48 53 sudoku life
```
