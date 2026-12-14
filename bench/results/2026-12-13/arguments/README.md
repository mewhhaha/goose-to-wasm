# Checking scalar expressions and arguments

The portable compiler rebuilt all frozen sources in **0.687 s** on FastCompile and **0.808 s** on the regular wtime-aot host. On FastCompile that is 2.98× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.4× to reach 205 ms. We compared against [`ea58975`](https://github.com/mewhhaha/goose-to-wasm/commit/ea5897518954ba21cbfd1e0358505eea3ea4a8c0) on the same input. Each pair used the same runner, input sources and compiler flags.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 80 paired builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.707 | 0.687 | 0.824 | 0.808 |
| Engine translation, ms | 101 | 100 | 207 | 206 |
| Guest execution, ms | 584 | 567 | 590 | 563 |
| Parsing, ms | 45.4 | 46.6 | 43.0 | 42.9 |
| Type checking before validation, ms | 177.0 | 149.0 | 176.7 | 148.6 |
| Worker handoff, ms | 10.7 | 10.5 | 10.3 | 10.7 |
| Lifetime checks, ms | 319 | 315 | 310 | 314 |
| Time waiting for the worker, ms | 26.1 | 27.5 | 31.0 | 29.5 |
| Worker optimization, ms | 122 | 123 | 118 | 117 |
| Worker emission, ms | 210 | 209 | 216 | 218 |
| CPU seconds | 2.192 | 2.188 | 3.244 | 3.251 |
| User instructions, billions | 20.94 | 20.51 | 25.67 | 25.29 |
| Peak RSS, MiB | 922 | 922 | 1,054 | 1,057 |
| Background CPUs | 2.06 | 1.58 | 1.79 | 2.26 |

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -3.39% for elapsed time (14 wins), -3.21% for guest execution and -2.06% for instructions. On the regular engine those changes were -3.24% (15 wins), -3.48% and -1.48%. A paired change compares runs in the same round. The table shows separate medians.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 26.1 to 27.5 ms. The times overlap, so the slower task determines when the compiler can write the result.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 3.45 busy logical CPUs and at most 5.2% CPU pressure preceded each build. We kept every timed run, including those where background load rose during the build.

## Reference runs


The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.581 | 0.554–0.621 | 390 | 1.35 |
| Native | 8 | 0.450 | 0.428–0.475 | 584 | 1.38 |
| V8 | 3 | 0.962 | 0.933–1.028 | 1,115 | 1.70 |
| Regular wtime-aot | 3 | 0.776 | 0.756–0.847 | 1,061 | 1.83 |
| FastCompile | 2 | 0.734 | 0.721–0.762 | 921 | 1.84 |
| FastCompile | 3 | 0.663 | 0.647–0.693 | 922 | 1.29 |
| Prepared wtime-aot | 3 | 0.574 | 0.560–0.579 | 794 | 1.56 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 19% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.594 | 5.94 | 390 | 1.15 |
| Compiler | Native | 2 | 0.552 | 7.29 | 537 | 2.09 |
| Compiler | Native | 4 | 0.455 | 7.19 | 556 | 1.56 |
| Compiler | Native | 8 | 0.437 | 7.47 | 584 | 0.62 |
| Compiler | FastCompile | 1 | 1.018 | 20.47 | 659 | 1.71 |
| Compiler | FastCompile | 2 | 0.734 | 20.48 | 921 | 1.76 |
| Compiler | FastCompile | 4 | 0.673 | 20.51 | 922 | 1.04 |
| Compiler | FastCompile | 8 | 0.668 | 20.51 | 923 | 0.65 |
| Squares | FastCompile before | 1 | 0.118 | 8.36 | 230 | 1.14 |
| Squares | FastCompile now | 1 | 0.118 | 8.38 | 230 | 1.29 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.48 s** (542×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.93 s** (280×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. The raw data also includes all runs outside the load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## Checking values before code generation

Expressions like `n + 1` need a decision about the type of the result. The checker used to try several conversions even when a value already had the required type. For example, a local `i64` passed to a function expecting an `i64` went through the argument checks once to select a function and again after that selection.

Now the checker recognizes scalar values that cannot require a rewrite. A reference also needs the same declared and inferred type before an argument can take this path. Narrowed references, globals, linear uses, encoded storage and coroutine arguments still go through the full argument checks. The checker keeps the integer rules for complements such as `~0` and for expressions whose width depends on their context.

[Instruction counts](stages.json) for the type checker fell from 2.199 billion (`stage37g`) to 1.774 billion (`stage45g`). The diagnostic host counted retired user instructions on the main thread in place of timestamps. All elapsed times use ordinary clocks.

### Experiments we left out

- A shortcut for conditions inside `assert` rejected two valid upstream programs, `optimizer/assert_ufcs.goose` and `storage/root_component_pool.goose`. After the assertion, the checker still needed to recognize that the references were present. We kept the original narrowing logic.
- Handling a single overload separately (`f40choice`) saved only about 4 million instructions compared with `f40basic`. Splitting the expression checker into two functions (`f41split`) added about 12 million. The larger specialization for function arguments (`f42args_stages`) duplicated the rules for implicit borrows. We kept the existing overload and conversion rules.

The [extra comparisons](arguments.json) cover 2,440 [generated programs](arguments.py). Both compilers accepted 1,152 and rejected 1,288, with identical diagnostics and identical output when code generation was requested. They include signed and unsigned conversions, shifts, complements, overloaded calls, narrowed optional references, and read-only and writable slices.

## Output and runtime checks

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 output comparisons matched. The three conformance suites had no unexpected failures, all 54 native checks passed, and upstream Goose v2026.6 checked the sources. The unit test report was `Ran 251 tests in 134.035s OK (skipped=1)`. The additional watch, Wasm and thread tests passed.

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. The engine versions and optimization settings were fixed throughout the paired measurements.

The [worker checks](checks.json) rebuilt the portable compiler byte for byte with V8 and wtime-aot, including tests for rejected declarations, empty external symbols, checked functions and valid input above the launch threshold. The [ordinary packet checks](packet-checks.json) repeated the comparison without the separate array transfer.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `ea58975`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Use each runner unchanged for both compilers. Set `CLI` to the standalone wtime-aot v0.14.0 executable. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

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
```

The [matched-build procedure](../../2026-12-12/selfhost-speed/README.md#matching-background-work) describes the separate comparison with upstream.
