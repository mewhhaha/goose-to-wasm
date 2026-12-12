# Smaller Wasm compiler, faster cold builds

The portable compiler rebuilt all frozen sources in **1.179 s** on FastCompile and **1.346 s** on the regular wtime-aot host. On FastCompile that is 1.73× the speed of the [historical 2.045 s run](../self-compile/README.md), which used an earlier source snapshot. It would take another 5.8× to reach 205 ms. The comparison below holds the input and host fixed.

## Paired cold builds

Each fresh process translated the Wasm compiler, read the sources, checked lifetimes, optimized at `-O2` and wrote the entire Wasm64 result. The compiler used three jobs. The host exposed eight threads with private worker memories. All 40 builds produced the same 9,892,635 bytes with SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. No engine cache, previous compiler output, resident service or training profile was used.

| Median | FastCompile before | FastCompile now | Regular before | Regular now |
| --- | ---: | ---: | ---: | ---: |
| Whole process, s | 1.470 | 1.179 | 1.758 | 1.346 |
| Engine translation, ms | 312 | 146 | 563 | 262 |
| Guest execution, ms | 1137 | 1002 | 1154 | 1057 |
| Lifetime checks, ms | 721 | 632 | 682 | 571 |
| Worker optimization, ms | 180 | 173 | 170 | 153 |
| Worker emission, ms | 368 | 348 | 529 | 505 |
| CPU seconds | 4.539 | 3.007 | 6.711 | 4.343 |
| User instructions, billions | 43.79 | 29.74 | 53.82 | 33.68 |
| Peak RSS, MiB | 1,223 | 1,139 | 1,543 | 1,292 |
| Background CPUs | 4.53 | 4.75 | 3.16 | 2.75 |

The [FastCompile pairs](quick-pairs.json) used the same experimental host throughout. The median paired reduction was 21.0% (10/10 faster) for elapsed time and 12.8% (10/10 faster) for guest execution. On the [regular host](stock-pairs.json) these were 22.9% (10/10 faster) and 9.6% (10/10 faster). Each percentage is the median of ten individual reductions. The table shows separate medians. Worker time overlaps the lifetime checks.

The [harness](../online-emission/bench.py) alternated the order of the variants on a Linux Ryzen 7 7800X3D. A one-second sample with at most 4.5 busy logical CPUs and at most 7.5% CPU pressure admitted a trial. It kept the result even if the load changed while the compiler ran.

## Reference runs

The [seven-way comparison](controls.json) used eight fresh processes for each configuration. Only the prepared configuration reused engine machine code. We rotated the starting configuration and reversed the order on alternate rounds. The other processes on the machine differed from those in the paired runs. These are separate measurements.

| Compiler or engine | Jobs | Median, s | Range, s | Peak RSS, MiB | Background CPUs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native | 1 | 0.983 | 0.862–1.597 | 394 | 7.56 |
| Native | 8 | 0.685 | 0.639–1.188 | 622 | 5.22 |
| V8 | 3 | 1.457 | 1.427–4.942 | 1,310 | 4.06 |
| Regular wtime-aot | 3 | 1.503 | 1.309–3.684 | 1,302 | 6.63 |
| FastCompile | 2 | 1.282 | 1.125–1.701 | 1,138 | 6.41 |
| FastCompile | 3 | 1.317 | 1.071–2.113 | 1,139 | 7.20 |
| Prepared wtime-aot | 3 | 1.191 | 1.071–2.546 | 975 | 7.18 |

On the same portable compiler, FastCompile used 39% fewer instructions than the regular engine for [startup through `--help`](startup.json) and 12% fewer for the full three-job rebuild. This compares engine policies. It does not isolate a compiler change.

## Building from the same source with upstream Goose

On the frozen `aeb051c` self-host, upstream Goose v2026.6 and Clang 23.1.5 produced a Linux x64 compiler in **292.65 s**. Native `goosew` produced a portable Wasm64 compiler in **0.71 s** (412×) or a standalone Linux x64 compiler through wtime-aot v0.14.0 in **1.26 s** (232×). The native comparison includes generating the intermediate Wasm. Each output then rebuilt the same portable compiler, byte for byte.

[All timings](front.json) include one upstream run, five initial trials per target, five matched trials per target and 40 outside the preset load window. As in the [original comparison](../selfhost-speed/README.md#matching-background-work), only matched trials enter the two `goosew` medians. They used eight jobs and ran within 1.5 background logical CPUs of the upstream run (4.05). The ratios use unrounded times.

## What changed

**The portable compiler dropped from 10,064,427 to 6,625,921 bytes.** Two optional flags affect how we build the compiler. They are off by default, including when that compiler builds another program.

- `--wasm-bundled-host` now recognizes the exact standard library signatures of `write_file_atomic`, `delete_file` and `make_dir`. Those [three imports](why.txt) kept the compiler on a more expensive array access path. They take read-only byte slices and return a Boolean. Programs that may receive an encoded array from a host keep checking its layout.
- `--wasm-outline` shares code for opening fresh empty arrays, appending byte literals and growing memory. It still checks region capacity, including zero-byte reservations. It evaluates the actual source slice once and keeps the caller's diagnostic location. An in-place construction or a destination that can forward updates retains its normal initialization.
- A 64-bit mask per scope and function frame rules out names before walking the full scope chain. A collision takes the original lookup path. The [instrumented compiler](nprobe.txt) rejected 2,336,546 of 2,630,163 block probes. [All 346,819 lookups](ncross.txt) agreed with the original implementation.
- Lifetime preparation visits a child directly and saves only pending siblings. Calls, captures and globals are still sorted. Six [logical fingerprints](lifetimes.txt) from discovery and validation matched before and after.

## Application performance and correctness

We checked [nine applications](runtime.json), including sorting and Mandelbrot. Each pair of compilers emitted identical C, Wasm32, Wasm64 and Linux x64 files, 36 matches in total. The x64 binaries came from wtime-aot v0.14.0. All nine produced the expected results. Identical artifacts remove code generation as a cause of application speed changes in this sample. The extra flags are optional for other programs. A new helper call can cost more on a hot path, so measure before enabling them more widely.

The [worker checks](checks.json) compared successful outputs and error diagnostics with native compilation. Running the compiler on wtime-aot and V8 reproduced the input wtime-aot compiler byte for byte, including 2,926 finalized functions. Neither run used cached engine code. The V8 input compiler has a smaller maximum memory, so we compare the files they produce with identical output settings.

The [qualification record](qualification.json) covers the original implementation, the separate Linux watcher repair and the final compiler. Plain Goose v2026.6 checked the sources. The verified native bootstrap used Clang 23 without a training profile. All 54 native checks and 6,940 split-native cases passed. The ordinary suite had two known gaps in 11,719 rows. The extra Wasm runs with both flags had two known gaps in 4,779 Wasm32 rows and six in 4,779 Wasm64 rows. No new failures occurred. The final unit run reported 249 tests with 19 skips because the isolated checkout lacked its host executables. All [17 affected tests](extrahost.txt) passed once those binaries were present, leaving the two usual skips. We also ran [four watch tests](option-watch.txt) with both flags.

### Save events on Linux

The first qualification and a full unit rerun each saw a stale diagnostic during a watch test. [Alternating old and new builds](watch-repeats.json) reproduced it three times on the old compiler. A truncate event could arrive before the first byte was written. We now wait for a close or replacement event for up to 16 ms only when a file appears to be mid-write. Closed saves and atomic replacements need no delay. Holding a file open still triggers a rebuild after the bounded wait.

With a 3 ms pause after truncation, [20 of 20 saves](watch-stress.log) produced an intermediate diagnostic before the fix and zero after it. In 10,721 output comparisons the only two differences from commit `1dfa6be` were the compiler's own `-O0` and `-O2` C files. Replacing the one embedded copy of `native/compiler_watch.h` reproduced [both hashes](header-check.json). The final comparison against that version had zero differences.

## Experiments

We used the same frozen sources and checked every output in these screens. Background load changed rapidly. We used the screens to decide which changes to retest, and used separate pairs for the final timings. [Prototype patches and diagnostic code](experiments.tar.gz) are for reproducing the experiments only.

- [Scope lookup vs. parallel body scanning](extra.json) and [combinations](combo.json) showed potential in offloading body scanning. That prototype needed a second return path from the emission worker. We kept the simpler local walk. [Lifetime value padding and narrower x64 loads](layout.json) did not establish a consistent win.
- [Early code sharing](folding.json) tried outlining each region acquisition, empty initialization, the memory growth branch and the full size test. Binaryen 133 with `-Os --all-features` produced a smaller but slower compiler. [Nine more pairs](coldslow.json) supported sharing the slow growth path. The final implementation retains the size test at the call site and restricts array setup to cases with no visible previous header.
- [Scope and layout changes with the smaller compiler](fscreen.json) included an experimental deferred wtime-aot translator. It delayed the first calls to several large functions. We kept full up-front validation and translation. The first combined build had [three pairs under a load limit](chosen2.json) and [ten pairs under heavy contention](chosen2-repeat.json).
- [Outlining every reservation](extract.json) reduced translation work but increased estimated guest work. We estimated that cost by subtracting [startup instructions](ex-start.json) from a full run. [Only direct string literals](strs.json) missed most inlined calls. [Following arguments through inlined helpers](lit-scan.json) reached those calls. See the [direct](str-start.json) and [inlined](lit-start.json) startup controls.
- [Adding the three missing standard imports](os-scan.json) removed repeated array mode tests. With those checks gone, sharing literal appends reduced the full count from 31.24 to 29.73 billion instructions. Sharing *all* appends got to 29.26 billion but increased the estimated work after [startup](os-start.json). We kept literal-only sharing.

For the archive, use commit `1dfa6be` as the base for `fold*.patch` and `outline-only.patch`. The latter reconstructs the first optional compiler. Apply the reservation, append and import prototypes on top of it. The scope, padding and body scan patches use the staged source tree produced by `stage_sources(..., pipeline=True)` at `1dfa6be`. The narrow-load patch targets the experimental x64 engine at `364356f`. The deferred translation files are exploratory engine code and require disposable build trees.

## Reproduce the self-build

Use the repository revision containing this report and a worktree at `1dfa6be`. Set `OLD` and `NEW` to the corresponding verified, unprofiled native compilers, `BEFORE` to the old worktree and `X` to a new absolute scratch directory. Prepare `$X/stock` from the ordinary pinned host and `$X/quick` from the [experimental build](../../../../host/wtime-aot/README.md#experimental-cold-runner) with `--quick`. The latter includes the experimental [copy change](https://github.com/mewhhaha/wtime/pull/5) at `364356f`. Both sides of each pair use the same host binary. Use Node 26.13.1 and allow user-mode performance counters on Linux x86-64. [Tool hashes](tools.json) include the upstream and native compilers, host binaries and both guest modules.

```bash
export GOOSEW_DAEMON=0
P=bench/results/2026-12-12
mkdir -p "$X/frozen"
git archive aeb051c 'selfhost/*.goose' stdlib native | tar -xf - -C "$X/frozen"
(cd "$X/frozen" && "$NEW" selfhost/main.goose --stdlib stdlib -O2 --jobs 1 \
    --wasm-memory64 --wasm-max-pages 4194304 -o "$X/check.wasm")
python3 -B "$BEFORE/selfhost/wasm-jobs/build.py" --compiler "$OLD" --pipeline -o "$X/base.wasm"
flags=(--pipeline --outline --bundled-host)
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" -o "$X/guest.wasm"
python3 -B selfhost/wasm-jobs/build.py --compiler "$NEW" "${flags[@]}" --v8 -o "$X/v8.wasm"
python3 -B selfhost/wasm-jobs/check.py --runner "$X/quick" --no-cache "${flags[@]}" \
    "$NEW" "$X/guest.wasm" "$X/v8.wasm" "$X/checks.json"
for host in quick stock; do
    WAIT=590 MAX_BUSY=4.5 MAX_PRESSURE=0.075 python3 -B "$P/online-emission/bench.py" \
        "$X" "$X/$host-pairs.json" 10 "base,$host,base.wasm,3" "compact,$host,guest.wasm,3"
done
WAIT=5 python3 -B "$P/shrink-checks/rebuild.py" "$X" "$NEW" 8
python3 -B "$P/shrink-checks/startup.py" "$X" > "$X/startup.json"
python3 -B "$P/shrink-checks/runtime.py" "$OLD" "$NEW" "$CLI" "$X/runtime.json"
```

The pair harness stops after its time limit if the machine remains busy. Check for ten complete pairs. The reference harness waits up to five seconds per build and keeps every timed trial. Only its prepared row uses an engine cache. For the native comparison follow the [upstream method](../selfhost-speed/README.md#reproduction) with the unprofiled compiler from this revision and the wtime-aot v0.14.0 CLI at `$CLI`. The trial and matching scripts are unchanged.
