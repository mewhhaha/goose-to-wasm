# Validating a program while its worker loads

The portable compiler rebuilt all frozen sources in **0.728 s** on FastCompile and **0.822 s** on the regular wtime-aot host. On FastCompile that is 2.81× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.6× to reach 205 ms. We compared against [`0407c4b`](https://github.com/mewhhaha/goose-to-wasm/commit/0407c4b832bcde3f6cc567ad99de09dacf5f192e) on the same input. The before columns use the previous runner and compiler. The new columns include both the host update and the checker changes.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 120 paired builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.757 | 0.728 | 0.843 | 0.822 |
| Engine translation, ms | 104 | 105 | 205 | 204 |
| Guest execution, ms | 635 | 607 | 614 | 591 |
| Worker handoff, ms | 10.8 | 10.5 | 9.9 | 10.1 |
| Lifetime checks, ms | 340 | 334 | 327 | 322 |
| Time waiting for the worker, ms | 29.1 | 14.8 | 27.3 | 19.3 |
| Worker optimization, ms | 123 | 121 | 114 | 114 |
| Worker emission, ms | 221 | 217 | 219 | 219 |
| CPU seconds | 2.250 | 2.231 | 3.260 | 3.256 |
| User instructions, billions | 21.83 | 21.74 | 26.46 | 26.38 |
| Peak RSS, MiB | 899 | 909 | 1,035 | 1,045 |
| Background CPUs | 2.30 | 2.24 | 1.81 | 2.02 |

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -3.49% for elapsed time (16 wins), -3.42% for guest execution and -0.45% for instructions. On the regular engine those changes were -3.39% (17 wins), -3.94% and -0.31%. A paired change compares runs in the same round. The table shows separate medians.

Holding the new host constant isolates the compiler changes. In [ten FastCompile pairs](quick-pairs.json), elapsed time went from 0.731 to 0.710 s and the median paired change was -1.92%. In [ten regular pairs](stock-pairs.json) the corresponding numbers were 0.825 to 0.804 s and -3.09%.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 29.1 to 14.8 ms. The times overlap, so the slower task determines when the compiler can write the result.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 3.45 busy logical CPUs and at most 5.2% CPU pressure preceded each build. We kept every timed run, including those where background load rose during the build.

## Reference runs


The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.619 | 0.608–0.638 | 371 | 0.89 |
| Native | 8 | 0.478 | 0.448–0.559 | 590 | 0.86 |
| V8 | 3 | 1.012 | 0.977–1.081 | 1,085 | 0.69 |
| Regular wtime-aot | 3 | 0.810 | 0.792–0.840 | 1,041 | 0.66 |
| FastCompile | 2 | 0.773 | 0.756–0.785 | 904 | 1.23 |
| FastCompile | 3 | 0.718 | 0.696–0.741 | 909 | 1.44 |
| Prepared wtime-aot | 3 | 0.613 | 0.596–0.631 | 781 | 0.75 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 18% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.624 | 6.58 | 371 | 0.21 |
| Compiler | Native | 2 | 0.558 | 7.97 | 540 | 0.67 |
| Compiler | Native | 4 | 0.485 | 7.80 | 558 | 1.06 |
| Compiler | Native | 8 | 0.472 | 8.12 | 589 | 1.20 |
| Compiler | FastCompile | 1 | 1.016 | 21.70 | 625 | 0.35 |
| Compiler | FastCompile | 2 | 0.787 | 21.70 | 903 | 1.51 |
| Compiler | FastCompile | 4 | 0.706 | 21.74 | 909 | 1.17 |
| Compiler | FastCompile | 8 | 0.720 | 21.74 | 908 | 1.25 |
| Squares | FastCompile before | 1 | 0.115 | 8.29 | 225 | 0.90 |
| Squares | FastCompile now | 1 | 0.124 | 8.31 | 226 | 1.96 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.47 s** (551×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.86 s** (301×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. The raw data also includes all runs outside the load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## What changed

Field lookup used to search the fields of a declaration in order on every access. On large, cold builds the checker remembers 2,048 recent results. The declaration, interned field name and padding rule must all match before a result can be used. Misses still follow the original search. Watch mode skips the table. In a separate diagnostic build all 69,046 hits matched a repeat of the original search. Thread validation also resolves a call's built-in identity once.

In the [optional pipeline](../../../../selfhost/wasm-jobs/README.md#parallel-body-finalization), a worker can unpack its private copy of the compiler tables while the parent validates the program. It waits for the parent's approval before using that copy. A deferred declaration rewrite, a failed check or an expired wait discards the copy. The parent retains responsibility for diagnostics, lifetime checks and the output file.

The [prototype comparison](prototypes.json) used the previous host and ten runs per variant. The original took 0.763 s. Overlapping validation alone took 0.743 s. Adding an identifier cache as well as a field cache took 0.746 s, compared with 0.740 s for the field cache and built-in changes without the identifier cache. We left the identifier cache out because it adds invalidation work and used about 10 MiB more memory here. A separate [branch table test](table.json) reduced retired instructions by about 0.4%. It required more changes to control flow than the measured benefit justified. Reserving the full memory limit up front also failed to give a usable build.

## Program execution

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and x64 files with both compilers. The native binaries produced the expected results. We separately compared Wtime revisions by running identical Wasm inputs with the regular runner. The [22 machine code comparisons](code.json) cover both address widths for 11 programs. A diagnostic host captured the x64 text section and checked program output.

| Wtime source | Comparison with previous pin |
| --- | --- |
| [21fc8ba](https://github.com/mewhhaha/wtime/commit/21fc8ba65be8f953cdace7b0bdcf545c9b168df7) | Previous pin |
| [v0.14.0, d318013](https://github.com/mewhhaha/wtime/commit/d318013ea4863676addffbe58f77108d2a53c314) | Same x64 bytes in all 22 cases. This is the new pin. |
| [4017e61](https://github.com/mewhhaha/wtime/commit/4017e61e274be4fb82668fc720d0c2f6085f9456) | [Later development build](later.json). The sieve took more instructions in an inner loop. |

A [longer sieve run](sieve.json) repeated the algorithm 56 times in each invocation. We alternated runners on the same core for 21 pairs. On the later development build, median paired guest CPU time rose 5.25% on Wasm32 and 7.86% on Wasm64. Retired instructions rose 2.07% and 1.99%. We kept the release pin.

### Single-use values in Wtime loops

In the sieve, a single use of the same address in the inner loop causes one reload per iteration. Allowing all such values to stay in registers helped the sieve but increased the maze instruction count by 3.6%. [A narrower experiment](https://github.com/mewhhaha/wtime/commit/7893fccac6d82087c1b5fb9b50661360adf480e6) allows this for small loops with a single cold return block and high register pressure. It has no effect on the release results above.

Compared with `4017e61`, [the experiment](loop-programs.json) preserved x64 code in 18 of 22 cases, including both maze builds. We measured the three affected or previously sensitive programs for 31 pairs each on the same core within each pair.

| Guest CPU time, median paired change | Wasm32 | Wasm64 | Invocations per run |
| --- | ---: | ---: | ---: |
| [Sieve](loop-sieve.json) | −5.00% | −5.87% | 56 |
| [Life](loop-life.json) | −0.32% | −0.27% | 14 |
| [Maze](loop-maze.json) | −0.49% | −0.53% | 120 |

With the same previous portable compiler, cold rebuild time changed by +0.14% over [14 pairs](loop-compiler.json) and +0.54% over [28 additional pairs](loop-repeat.json). Retired instructions increased 0.02% in both. The compiler's main thread used 0.31% and 0.24% less CPU respectively, with half the pairs favoring each version in both runs. These results show no clear self-build gain.

We tested host scheduling separately on [four workloads](../worker-arrays/transfer.py) using the same previous compiler throughout. The time columns show guest execution. The last two columns show median paired changes in execution time and whole-process instructions. A negative change means less work or time.

| Host | Program | Pairs | Before, ms | Now, ms | Elapsed | Instructions |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [FastCompile](transfer-quick.json) | Sorting | 24 | 61.33 | 61.64 | +0.68% | 0.00% |
| [FastCompile](transfer-quick.json) | Mandelbrot | 24 | 147.90 | 148.93 | +0.43% | 0.00% |
| [FastCompile](transfer-quick.json) | 8 launches of 16 MiB | 24 | 64.95 | 65.73 | +0.12% | 0.00% |
| [FastCompile](transfer-quick.json) | 160 launches of 64 B | 24 | 22.99 | 22.07 | +1.41% | -0.10% |
| [FastCompile](tiny-quick.json) | 160 launches of 64 B, repeat | 120 | 22.68 | 22.65 | -0.67% | +0.01% |
| [Regular](transfer-stock.json) | Sorting | 24 | 61.20 | 60.84 | -0.52% | 0.00% |
| [Regular](transfer-stock.json) | Mandelbrot | 24 | 149.06 | 148.91 | -0.45% | 0.00% |
| [Regular](transfer-stock.json) | 8 launches of 16 MiB | 24 | 90.69 | 92.35 | +0.22% | 0.00% |
| [Regular](transfer-stock.json) | 160 launches of 64 B | 24 | 21.55 | 23.18 | +3.42% | -0.08% |
| [Regular](tiny-stock.json) | 160 launches of 64 B, repeat | 120 | 22.31 | 22.66 | +1.15% | -0.01% |

The largest shifts in elapsed time were on repeated launches of tiny workers. The additional 120 pairs on each host gave different changes between the two engines, with instruction counts within 0.1%. These results do not establish a speedup for scheduled workers. Small timing changes in either direction remain possible.

## Compiler checks

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 output comparisons matched. The three conformance suites had no unexpected failures. All 54 native checks passed. The unit suite ran 251 tests with 12 skips. We also ran 17 Wtime host tests and the thread suite with the optional interpreter and Wasmtime runners installed. The extra watch and Wasm checks passed, and upstream Goose v2026.6 checked the sources.

The [worker checks](checks.json) rebuilt the portable compiler byte for byte with V8 and wtime-aot, including tests for rejected declarations, empty external symbols, checked functions and valid input above the launch threshold. The [ordinary packet checks](packet-checks.json) repeated the comparison without the separate array transfer.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `0407c4b`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Also build both runners in the previous worktree and save them as `$X/old-stock` and `$X/old-quick`. The two 20-pair comparisons include the host update. The two ten-pair comparisons hold the runner constant. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

```bash
export GOOSEW_DAEMON=0
P=bench/results/2026-12-12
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
WAIT=1200 MAX_BUSY=3.45 MAX_PRESSURE=0.052 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/verify.json" 20 base,old-quick,base.wasm,3 compact,quick,guest.wasm,3
WAIT=1200 MAX_BUSY=3.45 MAX_PRESSURE=0.052 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/regular.json" 20 base,old-stock,base.wasm,3 compact,stock,guest.wasm,3
for host in quick stock; do
    WAIT=1200 MAX_BUSY=3.45 MAX_PRESSURE=0.052 python3 -B "$P/online-emission/bench.py" \
        "$X" "$X/$host-pairs.json" 10 "base,$host,base.wasm,3" "compact,$host,guest.wasm,3"
done
WAIT=150 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
ln -s "$NEW" "$X/goosew"
mkdir -p "$X/small"
git archive aeb051c stdlib native examples/squares.goose | tar -xf - -C "$X/small"
python3 -B "$P/fields/other.py" "$X" 4
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
for host in stock quick; do
    python3 -B bench/results/2026-12-13/worker-arrays/transfer.py \
        "$OLD" "$OLD" "$X/old-$host" "$X/$host" "$X/transfer-$host.json" --rounds 24
    python3 -B bench/results/2026-12-13/worker-arrays/transfer.py \
        "$OLD" "$OLD" "$X/old-$host" "$X/$host" "$X/tiny-$host.json" --case small --rounds 120
done
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs per host and 20 per host for the combined change. The reference harness waits up to 150 seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../../2026-12-12/selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. The single upstream measurement is shared with the [effects comparison](../effects/README.md). We allowed up to 1,500 seconds to collect matches using the same preset load window.

To compare generated machine code, apply [the diagnostic patch](diagnostic.patch) to the current regular runner. Build one copy for each wtime revision in the table above. Change the `wtime-aot-host` revision in the manifest and refresh its lockfile in a scratch copy. Pass the resulting runners as `PREVIOUS`, `RELEASE` and `NEXT`. The diagnostic host records the native code generated for each module before execution. It also supplies Mandelbrot inputs and counts retired instructions in the guest thread. These runs are separate from the cold compiler measurements.

```bash
probe=bench/results/2026-12-13/validation/programs.py
python3 -B "$probe" "$PREVIOUS" "$RELEASE" "$OLD" "$X/code.json" 1 1
python3 -B "$probe" "$PREVIOUS" "$NEXT" "$OLD" "$X/later.json" 11 1
python3 -B "$probe" "$PREVIOUS" "$NEXT" "$OLD" "$X/sieve.json" 21 56 sieve
```


For the small-loop comparison build the diagnostic runner with Rust 1.99.0 and set `wtime-aot-host` to a local path at each of the two revisions. Keep the same host source on both sides. Set `MAIN` to the runner for `4017e61` and `LOOPS` to the runner for `7893fcc`.

```bash
python3 -B "$probe" "$MAIN" "$LOOPS" "$OLD" "$X/loop-programs.json" 5 1
python3 -B "$probe" "$MAIN" "$LOOPS" "$OLD" "$X/loop-sieve.json" 31 56 sieve
python3 -B "$probe" "$MAIN" "$LOOPS" "$OLD" "$X/loop-life.json" 31 14 life
python3 -B "$probe" "$MAIN" "$LOOPS" "$OLD" "$X/loop-maze.json" 31 120 maze
ln -s "$MAIN" "$X/before-loop"
ln -s "$LOOPS" "$X/after-loop"
WAIT=1500 MAX_BUSY=3.45 MAX_PRESSURE=0.052 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/loop-compiler.json" 14 base,before-loop,base.wasm,3 compact,after-loop,base.wasm,3
WAIT=1500 MAX_BUSY=2.65 MAX_PRESSURE=0.034 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/loop-repeat.json" 28 base,before-loop,base.wasm,3 compact,after-loop,base.wasm,3
```
