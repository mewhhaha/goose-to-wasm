# Sending compiler tables to private Wasm workers

The portable compiler rebuilt all frozen sources in **0.743 s** on FastCompile and **0.855 s** on the regular wtime-aot host. On FastCompile that is 2.75× the speed of the [historical 2.045 s run](../../2026-12-12/self-compile/README.md), which used a different engine configuration and source snapshot. It would take another 3.6× to reach 205 ms. We compared against [`9284029`](https://github.com/mewhhaha/goose-to-wasm/commit/928402962ef4f2b52e55fb59e017987497327ae5) on the same input. The before columns use the previous runner and compiler. The new columns include both the host update and the optional `--worker-arrays` compiler build.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 152 paired builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 0.763 | 0.743 | 0.902 | 0.855 |
| Engine translation, ms | 101 | 100 | 209 | 204 |
| Guest execution, ms | 642 | 625 | 660 | 620 |
| Worker handoff, ms | 21.1 | 10.2 | 21.4 | 10.1 |
| Lifetime checks, ms | 337 | 331 | 339 | 328 |
| Time waiting for the worker, ms | 30.8 | 27.3 | 53.1 | 29.3 |
| Worker optimization, ms | 123 | 119 | 118 | 114 |
| Worker emission, ms | 216 | 214 | 221 | 220 |
| CPU seconds | 2.250 | 2.236 | 3.312 | 3.274 |
| User instructions, billions | 21.81 | 21.83 | 26.42 | 26.46 |
| Peak RSS, MiB | 1,107 | 899 | 1,233 | 1,034 |
| Background CPUs | 1.39 | 1.27 | 2.44 | 2.38 |

For the two ten-pair comparisons we kept the new runner fixed on both sides.

In [ten FastCompile pairs with a wider load window](quick-pairs.json), the median time went from 0.777 to 0.746 s. The new build finished first in 9 pairs. The median paired change was -4.09% for elapsed time, +0.11% for instructions and -1.18% for CPU time.

The [ten regular pairs in that window](stock-pairs.json) went from 0.921 to 0.883 s. Median paired changes were -2.67% for elapsed time, +0.14% for instructions and -0.97% for CPU time.

The table uses [20 FastCompile pairs](verify.json) and [20 regular pairs](regular.json). On FastCompile, median paired changes were -2.36% for elapsed time (17 wins), -2.46% for guest execution and +0.11% for instructions. On the regular engine the median paired changes were -5.85% for elapsed time (19 wins), -6.10% for guest execution and +0.14% for instructions. On FastCompile, the worker handoff took 50.6% less time and peak memory fell 18.7%. On the regular engine those reductions were 53.8% and 16.1%. A paired change compares runs in the same round. The table shows separate medians.

The main thread ran lifetime checks at the same time as optimization and Wasm emission. Its median wait for the worker went from 30.8 to 27.3 ms. The times overlap, so the slower task determines when the compiler can write the result.

The [harness](../../2026-12-12/online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure preceded each build in the two ten-pair comparisons. For the two sets of 20 pairs we required at most 2.75 busy CPUs and 4% pressure. We kept every timed run, including those where background load rose during the build.

## Reference runs


The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.657 | 0.639–0.739 | 387 | 2.84 |
| Native | 8 | 0.496 | 0.490–0.529 | 598 | 2.63 |
| V8 | 3 | 1.055 | 1.027–1.095 | 1,086 | 2.74 |
| Regular wtime-aot | 3 | 0.868 | 0.853–0.950 | 1,033 | 2.80 |
| FastCompile | 2 | 0.823 | 0.810–0.865 | 898 | 2.91 |
| FastCompile | 3 | 0.774 | 0.743–0.800 | 900 | 2.72 |
| Prepared wtime-aot | 3 | 0.658 | 0.638–0.691 | 773 | 2.95 |

On the same portable compiler, FastCompile used 41% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 17% fewer for the full three-job rebuild. This compares engine policies. Both hosts ran identical input modules.

## Job limits and a small program

[Four runs per setting](other.json) used a fresh process for every build. The job limit is a ceiling. The portable pipeline runs at most three compiler jobs, including the main thread. The engine can use eight threads to translate the compiler itself. Each run checked the whole output against a native build.

| Input | Compiler | Job limit | Median, s | Instructions, billions | Peak RSS, MiB | Background CPUs |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Compiler | Native | 1 | 0.689 | 6.62 | 387 | 2.45 |
| Compiler | Native | 2 | 0.644 | 8.01 | 545 | 3.47 |
| Compiler | Native | 4 | 0.511 | 7.84 | 565 | 2.17 |
| Compiler | Native | 8 | 0.501 | 8.16 | 599 | 2.28 |
| Compiler | FastCompile | 1 | 1.139 | 21.80 | 641 | 3.70 |
| Compiler | FastCompile | 2 | 0.834 | 21.80 | 898 | 3.21 |
| Compiler | FastCompile | 4 | 0.767 | 21.83 | 900 | 2.53 |
| Compiler | FastCompile | 8 | 0.781 | 21.83 | 899 | 2.67 |
| Squares | FastCompile before | 1 | 0.143 | 8.25 | 226 | 4.51 |
| Squares | FastCompile now | 1 | 0.132 | 8.29 | 225 | 3.69 |

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **260.51 s**. Native `goosew` produced a portable Wasm64 compiler in **0.49 s** (529×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **0.92 s** (282×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include the [previous upstream measurement](../effects/README.md#building-from-the-same-source-with-upstream-goose), five new initial trials and five matched trials for each target. The raw data also includes all runs outside the load window. As in the [original comparison](../../2026-12-12/selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (1.80). The ratios use unrounded times.

## Transferring worker arrays

With [`--worker-arrays`](../../../../selfhost/wasm-jobs/README.md#transferring-compiler-tables), the portable compiler can pass large tables to the host without building a second copy in a temporary packet. The host takes a snapshot synchronously. Each worker reads that snapshot directly into its own fixed regions. Both sides keep their private memories. An array with a flat wire layout travels separately only if its used elements span at least 64 KiB. Smaller arrays stay inside the packet. The compiler still checks the entire program, including lifetimes. Compiling it with this option leaves the default output of the resulting compiler unchanged. Custom runners can keep using the ordinary packet by omitting the option.

In [16 pairs on the new FastCompile host](new-packet.json), the only change was this option on the same compiler sources. The median elapsed time went from 0.774 to 0.750 s (-2.87% within pairs, 13 wins). The median handoff went from 24.0 to 10.6 ms and peak RSS from 1,106 to 900 MiB. Before each timed build the harness required at most 3.45 busy logical CPUs and 5.2% CPU pressure.

The [prototype](prototype.json) used a series of host calls to stage each table before launching a worker. It reduced handoff time from 23 to about 10 ms in an earlier build. The final implementation groups the ranges into [one request](../../../../docs/TARGET.md#separate-worker-arrays) so the host can process the whole launch together.

## Program execution

The host used to create a linker, allocate names and register the same callbacks at every launch. The regular and FastCompile runners now resolve these imports once per module. Each invocation still gets a fresh Store, instance and memory. This is separate from caching machine code between builds.

The [harness](transfer.py) compared both regular wtime-aot runners on byte-identical Wasm64, then compared the two transfer methods on the new runner. We timed [24 rounds](transfer.json) per case, rotating and reversing the order. The worker program [checks a sum and mutates both copies independently](transfer.goose). The Mandelbrot case fixes its three inputs at 768, 512 and 1 because the runner lacks the benchmark's input import. Sorting uses the ordinary example and expected output.

| Program | Change | Before, ms | After, ms | Paired time | Paired CPU | Faster |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Sorting | Host update | 60.85 | 59.81 | -1.69% | +0.39% | 14/24 |
| Mandelbrot | Host update | 147.60 | 148.68 | +0.46% | +0.28% | 11/24 |
| 160 launches with 64 B each | Host update | 23.44 | 22.01 | -5.30% | -3.90% | 22/24 |
| 160 launches with 64 B each | Adaptive transfer | 22.01 | 21.64 | -3.24% | -0.89% | 14/24 |
| 8 launches with 16 MiB each | Host update | 90.23 | 89.99 | -0.46% | -0.22% | 12/24 |
| 8 launches with 16 MiB each | Adaptive transfer | 89.99 | 27.19 | -69.94% | -63.92% | 24/24 |

Time covers guest execution including worker launches. CPU includes startup and translation. Negative values mean less time. These short tests are sensitive to scheduling. Raw measurements include elapsed time, retired instructions and peak memory.

### Small packets and worker setup

The first version [sent even empty arrays separately](initial/always-separate.patch). Its [20 FastCompile pairs](initial/verify.json), [20 regular pairs](initial/regular.json) and [16 pairs on one host](initial/new-packet.json) showed faster self-builds. The [program tests](initial/transfer.json) found extra work on tiny messages. In [120 additional rounds](initial/small-repeat.json) a separate call for every 64-byte array changed execution time by +2.28%, CPU by +1.94% and instructions by +6.14% on the same host. We dropped that version. See the [original tool hashes](initial/tools.json).

Before reusing import definitions we measured the cutoff alone. It still cost 1.97% in [120 rounds](relink/small-repeat.json) on the same host. We kept [the intermediate source change](relink/per-launch.patch), [tool hashes](relink/tools.json), [program tests](relink/transfer.json), [paired FastCompile](relink/verify.json) and [regular self-builds](relink/regular.json) separately.

We repeated [120 rounds](small-repeat.json) with the cutoff and one linker per module. For the same small messages, the host update alone changed execution time by -9.27% and CPU by -6.86%. On that new host, enabling adaptive transfer changed execution time from 21.68 to 21.66 ms (+0.15% within pairs, 57 wins), CPU by -0.46% and instructions by +3.34%. Compared with the original host and packet, the combined change saved 9.02% of execution time and 43.75% of instructions. Instruction counts include compilation of the additional imports and both transfer branches.

## Compiler checks

[Qualification](qualification.json) used an unprofiled fixed-point bootstrap. All 10,721 default comparisons matched. The three conformance suites had no unexpected failures, all 54 native checks passed, and the unit suite ran 251 tests with two skips. The extra ten watch and Wasm checks passed, and upstream Goose v2026.6 checked the sources. The [worker checks](checks.json) rebuilt the portable compiler byte for byte with both V8 and wtime-aot. The [ordinary packet checks](packet-checks.json) repeated that comparison without separate arrays. The regular wtime-aot runner used `21fc8ba`. We also tested the interpreter host with the wtime v0.14.0 workspace (`d318013`). All 14 Rust host tests passed. The new nested worker case also exercised Node and the JavaScript browser host through the Node test harness.

All [nine runtime programs](runtime.json) produced identical C, Wasm32, Wasm64 and Linux x64 files, and their native binaries produced the expected results. All [22 outlined Wasm comparisons](outline.json) produced identical modules and expected results. The [harness](../effects/outline.py) runs each identical output once per compiler. Those individual execution times are too short to establish a speed change.

On [1,856 borrowing cases](borrows.json) from the [previous generator](../holders/borrows.py), the two compilers emitted identical modules for 1,032 programs and identical diagnostics for 824.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `9284029`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Also build both runners in the previous worktree and save them as `$X/old-stock` and `$X/old-quick`. The two 20-pair comparisons include the host update. The two ten-pair comparisons hold the runner constant. Set `DIAGNOSTIC` to the regular Store host built with the [timing patch](../../2026-12-12/shrink-checks/diagnostic.patch) and wtime at `364356f`. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

```bash
export GOOSEW_DAEMON=0
P=bench/results/2026-12-12
mkdir -p "$X/frozen"
git archive aeb051c 'selfhost/*.goose' stdlib native | tar -xf - -C "$X/frozen"
(cd "$X/frozen" && "$NEW" selfhost/main.goose --stdlib stdlib -O2 --jobs 1 \
    --wasm-memory64 --wasm-max-pages 4194304 -o "$X/check.wasm")
python3 -B "$BEFORE/selfhost/wasm-jobs/build.py" --compiler "$OLD" --pipeline --outline --bundled-host -o "$X/base.wasm"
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
WAIT=1200 MAX_BUSY=2.75 MAX_PRESSURE=0.04 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/verify.json" 20 base,old-quick,base.wasm,3 compact,quick,guest.wasm,3
WAIT=1200 MAX_BUSY=2.75 MAX_PRESSURE=0.04 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/regular.json" 20 base,old-stock,base.wasm,3 compact,stock,guest.wasm,3
WAIT=900 MAX_BUSY=3.45 MAX_PRESSURE=0.052 python3 -B "$P/online-emission/bench.py" \
    "$X" "$X/new-packet.json" 16 base,quick,packet.wasm,3 compact,quick,guest.wasm,3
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
python3 -B bench/results/2026-12-13/worker-arrays/transfer.py \
    "$OLD" "$NEW" "$X/old-stock" "$X/stock" "$X/transfer.json" --rounds 24
python3 -B bench/results/2026-12-13/worker-arrays/transfer.py \
    "$OLD" "$NEW" "$X/old-stock" "$X/stock" "$X/small-repeat.json" --case small --rounds 120
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs per host and 20 per host in the tighter load window. The reference harness waits up to 150 seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../../2026-12-12/selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. The single upstream measurement is shared with the [effects comparison](../effects/README.md). We allowed up to 1,500 seconds to collect matches using the same preset load window.


To reproduce the earlier variants, apply [the per-launch linker patch](relink/per-launch.patch) with `patch -p1` before rebuilding the two runners. For the original transfer rule also apply [the compiler patch](initial/always-separate.patch) before bootstrapping `NEW` and rebuilding the guest modules. The intermediate measurements used the same frozen inputs with different host binaries. Their [startup](relink/startup.json), [reference builds](relink/controls.json), [job limits](relink/other.json), [FastCompile pairs](relink/quick-pairs.json), [regular pairs](relink/stock-pairs.json) and [transfer comparison](relink/new-packet.json) are separate from the main tables.
