# Parsing names and checking local bindings

The portable compiler rebuilt all frozen sources in **0.705 s** on FastCompile and **0.809 s** on the regular wtime-aot host. On FastCompile that is 2.90× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.4× to reach 205 ms. We compared against [`9f775a1`](https://github.com/mewhhaha/goose-to-wasm/commit/9f775a10cb206cdeb8f58052a8a83887950e73fa) on the same input. Each pair used the same runner, input sources and compiler flags.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 80 paired builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.718 | 0.705 | 0.811 | 0.809 |
| Engine translation, ms | 98 | 97 | 194 | 197 |
| Guest execution, ms | 604 | 590 | 588 | 588 |
| Parsing, ms | 55.9 | 47.1 | 49.2 | 43.9 |
| Type checking before validation, ms | 181.6 | 176.7 | 178.2 | 174.2 |
| Worker handoff, ms | 10.4 | 10.4 | 10.3 | 10.1 |
| Lifetime checks, ms | 319 | 321 | 311 | 322 |
| Time waiting for the worker, ms | 24.0 | 19.9 | 24.6 | 23.1 |
| Worker optimization, ms | 120 | 124 | 114 | 119 |
| Worker emission, ms | 211 | 213 | 217 | 220 |
| CPU seconds | 2.236 | 2.225 | 3.253 | 3.261 |
| User instructions, billions | 21.74 | 21.46 | 26.38 | 26.16 |
| Peak RSS, MiB | 908 | 902 | 1,044 | 1,039 |
| Background CPUs | 0.94 | 0.37 | 1.18 | 1.25 |

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -1.98% for elapsed time (15 wins), -2.18% for guest execution and -1.27% for instructions. On the regular engine those changes were -0.45% (13 wins), -0.47% and -0.84%. A paired change compares runs in the same round. The table shows separate medians.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 24.0 to 19.9 ms. The times overlap, so the slower task determines when the compiler can write the result.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 3.45 busy logical CPUs and at most 5.2% CPU pressure preceded each build. We kept every timed run, including those where background load rose during the build.

## Reference runs


The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.613 | 0.594–0.645 | 386 | 0.96 |
| Native | 8 | 0.472 | 0.437–0.508 | 585 | 0.72 |
| V8 | 3 | 1.028 | 1.004–1.066 | 1,077 | 1.30 |
| Regular wtime-aot | 3 | 0.810 | 0.796–0.874 | 1,040 | 0.80 |
| FastCompile | 2 | 0.778 | 0.776–0.787 | 901 | 1.31 |
| FastCompile | 3 | 0.724 | 0.701–0.743 | 902 | 1.38 |
| Prepared wtime-aot | 3 | 0.623 | 0.613–0.638 | 775 | 1.39 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 18% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.593 | 6.39 | 386 | 0.21 |
| Compiler | Native | 2 | 0.571 | 7.85 | 537 | 0.38 |
| Compiler | Native | 4 | 0.483 | 7.69 | 559 | 0.42 |
| Compiler | Native | 8 | 0.466 | 8.00 | 587 | 0.38 |
| Compiler | FastCompile | 1 | 1.025 | 21.42 | 636 | 0.32 |
| Compiler | FastCompile | 2 | 0.779 | 21.43 | 901 | 0.99 |
| Compiler | FastCompile | 4 | 0.723 | 21.46 | 902 | 0.39 |
| Compiler | FastCompile | 8 | 0.720 | 21.46 | 902 | 0.23 |
| Squares | FastCompile before | 1 | 0.129 | 8.31 | 226 | 2.73 |
| Squares | FastCompile now | 1 | 0.126 | 8.34 | 222 | 2.83 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.47 s** (556×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.86 s** (304×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. The raw data also includes all runs outside the load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## Scanning names and checking local bindings

The lexer packs the first eight bytes of an identifier into a word. That word identifies short names exactly because source identifiers contain no NUL bytes. A multiplication chooses a candidate keyword slot, then a full comparison confirms the spelling. Longer names use a hash and byte comparison. The compiler records each name once, including whether it can introduce a declaration such as `trusted fn`. A contextual word still works as a variable name.

When checking an ordinary top-level function, the compiler now indexes its active local bindings by name. Each block records what it shadows. Exiting the block restores those bindings. The index covers parameters and ordinary locals. Nested functions, namespaces, special declarations and untracked scopes keep the full lookup. The compiler still resolves global symbols and overloads through the existing scope tables.

In the [instruction samples](stages.json), parsing fell from 929 to 744 million instructions. Type checking outside the lifetime and worker steps went from 2.31 to 2.20 billion. A diagnostic host counted retired user instructions on the calling thread in place of each timestamp. The samples are for choosing changes. The elapsed times above use unmodified clocks and separate processes.

We tried a direct table for global symbols (`tonlyglob29`). It saved about 2 million instructions over `tsimple29`. An early version of the combined index (`trialsafe28env`) saved a little more but could lose entries from small global scopes after rolling back an edit. We kept the local index alone. Two other parser shortcuts changed compiler behavior. Reusing raw string bytes changed diagnostic columns, and filtering declarations too early missed functions in `const if` blocks.

## Output and runtime checks

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 output comparisons matched. The three conformance suites had no unexpected failures, all 54 native checks passed, and upstream Goose v2026.6 checked the sources. The unit test report was `Ran 251 tests in 150.448s OK (skipped=1)`. The additional watch, Wasm and thread tests passed.

A diagnostic compiler checked each accelerated local lookup against the full scope walk during another 10,721 comparisons. Both the diagnostic compiler and the final compiler matched the baseline compiler in 881 [additional cases](spellings.py). These include every byte in source text, two long identifiers with the same hash, 6,200 shuffled names, invalid syntax, shadowing and qualified calls.

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. The engine versions and optimization settings were fixed throughout the paired measurements.

The [worker checks](checks.json) rebuilt the portable compiler byte for byte with V8 and wtime-aot, including tests for rejected declarations, empty external symbols, checked functions and valid input above the launch threshold. The [ordinary packet checks](packet-checks.json) repeated the comparison without the separate array transfer.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `9f775a1`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Use each runner unchanged for both compilers. Set `CLI` to the standalone wtime-aot v0.14.0 executable. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

```bash
export GOOSEW_DAEMON=0
P=bench/results/2026-12-12
NAMES=bench/results/2026-12-13/names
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
python3 -B "$NAMES/spellings.py" "$OLD" "$NEW" stdlib
```

The [matched-build procedure](../../2026-12-12/selfhost-speed/README.md#matching-background-work) describes the separate comparison with upstream.
