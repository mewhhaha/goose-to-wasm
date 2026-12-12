# Cold Wasm64 self-builds with FastCompile

The [opt-in runner](../../../../host/wtime-aot/README.md#experimental-cold-runner) finished all eight paired builds sooner. It translates the Wasm compiler faster at the expense of slower code. Use the regular runner for compute-heavy programs. The standard compiler, validation rules, optimization level for Goose output and default engine remain unchanged.

## Full self-builds

[Eight pairs under lighter load](idle.json) · [Harness](bench.py) · [Startup control](startup.json) · [Engine change](https://github.com/mewhhaha/wtime/pull/4)

| Metric | Regular | FastCompile | Median change within pairs |
| --- | ---: | ---: | ---: |
| Process elapsed | 1.840 s | 1.639 s | −11.0% |
| Engine translation | 554 ms | 275 ms | −49.0% |
| Guest execution | 1.255 s | 1.342 s | +7.1% |
| CPU across threads | 6.577 s | 4.725 s | −28.3% |
| User instructions | 54.53 billion | 46.37 billion | −15.0% |
| Peak RSS | 1,543 MiB | 1,221 MiB | −21.0% |
| Other busy logical CPUs | 3.10 | 2.95 | |

The first two columns are independent medians. The last is the median of 100 × (FastCompile / regular − 1) within each round. Each host went first four times. The wall clock started before process launch and stopped on exit. All builds read the complete source tree, checked it, optimized at `-O2` and wrote the same 9,892,635 bytes. The harness removed prior output and checked every byte and worker selection outside the timer. Both hosts used the same compiler guest, two compiler jobs, eight host threads available to Goose and private memories. Engine translation could use all 16 logical CPUs. No profile, training, daemon, prepared code or compiler output cache participated. Filesystem caches could remain warm.

Before each run the harness required at most 3.5 busy logical CPUs and 3% Linux CPU pressure over one second. During two FastCompile runs background use rose above 3.5 CPUs. All 16 runs are included. Within each pair, background load differed by less than one CPU. Elapsed times ranged from 1.824 to 1.977 s and 1.566 to 1.721 s. Under [heavier load](repeat.json) we saw a larger apparent benefit of 15.3%, with less evenly matched background activity. The [first eight pairs](pairs.json) used a development binary with the short-run label left in the timing output. It selected FastCompile. Both subsequent sets used the packaged binary and corrected label.

A fresh `--help` invocation used 33.97 vs 22.09 billion instructions across [four trials per host](startup.json). Startup is already included in full runs. The guest ran slower in all eight lighter-load pairs. Even eliminating the entire measured translation interval would leave well over a second of work. The 1.5 s milestone and 205 ms target remain open.

## Reference runs

The [separate comparison](controls.json) rotated seven modes through four rounds with about four other busy CPUs. [The harness](controls.py) verifies the same output with one or two compiler jobs in Wasm and one or eight jobs natively. Only the prepared control reuses engine machine code, primed in an untimed build.

| Compiler and host | Jobs | Median elapsed | Peak RSS |
| --- | ---: | ---: | ---: |
| Native | 1 | 0.909 s | 397 MiB |
| Native | 8 | 0.680 s | 624 MiB |
| V8 via Node 26.13.1 | 2 | 1.619 s | 1,379 MiB |
| wtime-aot regular | 2 | 1.950 s | 1,553 MiB |
| wtime-aot FastCompile | 1 | 2.361 s | 759 MiB |
| wtime-aot FastCompile | 2 | 1.764 s | 1,222 MiB |
| wtime-aot prepared | 2 | 1.345 s | 999 MiB |

V8 uses the guest's 16 GiB layout. Both AOT modes use its sparse 256 GiB layout. The [earlier low-contention run](../self-compile/README.md) used different sources, guest and engine. Its 565 ms native and 2,045 ms cold results are historical references.

## What the engine spends time on

The [first-entry probe](coverage.py) marks each function once per private instance. We observed 1,003 entries for 988 distinct functions out of 2,950. Functions never entered accounted for **60.2% of body bytes** and **58.0% of measured optimization and register allocation time**. The second figure combines per-function median durations across three independent translations of the original guest, summed across worker threads. It includes scheduling delays and cannot be subtracted from elapsed time. The instrumented guest only collected coverage and never influenced code generation. [Probe patch](time.patch) · [Traces](traces.tar.gz) · [Analysis](analyze.py) · [Counts](coverage.json)

FastCompile validates the full module and schedules larger functions first. It lowers each eligible Store function to SSA, removes unnecessary block parameters, allocates registers and emits code in one worker task. It retains Memory64 addressing, host imports, traps and private instances. It does not promote functions at runtime. The [initial screen](fast.json) tried optimizing functions with loops plus functions of at most 128 or 1,024 instructions. Those choices used 51.63 and 51.40 billion instructions versus 46.37 billion with the same reduced passes everywhere. Two rounds per choice were enough to reject these thresholds for this workload.

An earlier attempt to adapt the standalone direct emitter trapped during the self-build. Mixed variants produced the correct output but fell back to serial compilation. The new Store path excludes the direct emitter. The [eight compiler checks](checks.json) matched native output, error status and diagnostics. All [192 example runs](examples.json) matched expected output across eight programs, two address widths, two runners and six repetitions. The Memory64 Life example spent a median of 25.5 ms executing versus 4.8 ms on the regular host. These example timings came from a separate build of the runner before adding the release tests to its patch. Both builds passed the same eight diagnostic checks.

## Where the compiler waits

On FastCompile the median parse took 80 ms. The combined type-check timer was 1,248 ms, including the 21 ms emitter launch, 733 ms of lifetime checking and a 203 ms join. The residual was 288 ms by per-run subtraction. The worker spent 184 ms optimizing and 701 ms emitting while the parent ran lifetime checks. The timers overlap. A shorter lifetime check can shift work into the join. Improving the emitter and checker together is necessary for a large gain.

### Compact lifetime effects

[Serial replay counts](replay.py) and [effect kinds](kinds.py) measured 24,457 summary replays with 269,153 effects. All calls had nonempty mappings. Shrinks accounted for 267,390 effects, including 241,222 singleton sets. Only 71 repeated a place ID within the same call. Even identical IDs may need distinct checks. [Counts](effects.json) · [Analysis](count.py)

The [prototype](shrink.patch) mapped simple shrink effects by site, type and place before loading a full effect record. It retained the caller's lifetime checks. Four [full pairs](shrink.json) saved 0.086% of instructions, won twice on elapsed time and used 2.3% more peak memory. We dropped this change. A larger redesign would need to reduce the state each check reads, including its transitive dependencies.

### More validators

We reapplied the [bounded validator experiment](../lifetime-workers/README.md) to the current guest. All [12 builds](parallel.json) reproduced the reference bytes with no fallback. Each split run merged 1,893 contexts. The parent participates and the validator count caps at four.

| Requested jobs | Extra validator instances | Median elapsed | Peak RSS | Total launch payload |
| --- | ---: | ---: | ---: | ---: |
| 2 | 0 | 2.301 s | 1,221 MiB | [108 MB](p2.txt) |
| 4 | 2 | 3.028 s | 2,095 MiB | [414 MB](p4.txt) |
| 8 | 3 | 2.852 s | 2,483 MiB | [566 MB](p8.txt) |

The two-job guest won all eight comparisons. The split guests used about 13% more instructions. The [host trace](traffic.patch) recorded 152,679,132 bytes per extra launch for replies under 1 MB each. This measures packet sizes in separate verified runs, excluding internal copies. A useful next experiment would give a worker a bounded slice of the dependency graph with immutable input summaries. Repeating the entire state transfer for more validators has no measured benefit here.

### Linux x64 output

Using the same binaries as the [previous native comparison](../wtime-013/README.md#building-a-native-executable), the standard compiler took **1.193 s** and the Goose worker took **0.937 s**. Both used eight jobs and the in-process wtime library at `21fc8ba`. Background work used 3.28 and 3.18 logical CPUs. These runs measure native Goose producing a Linux executable. They do not measure the portable guest or FastCompile.

The worker won [all eight matched pairs](native.json) with 21.7% less time, 6.2% less CPU and 3.7% fewer instructions by paired medians. Every ELF matched. Three additional pairs outside the load thresholds are in the file. The lower absolute times than in the previous comparison reflect different test conditions. To reproduce, follow the [same build steps](../wtime-013/README.md#reproduction) and run [matched.py](../aot-jobs/matched.py). All four native tool hashes match the `current-run` and `final-worker` entries in [tools.json](../wtime-013/tools.json).

## Starting native code generation early

This separate experiment revisited the [archived streaming driver](../aot-stream/README.md) at its original wtime v0.12.0 pin. A [scan](layout.py) of the frozen output found that 1,398 functions reading the stack limit account for 7,895,125 of 9,357,062 body bytes. If that read could be handled later, the fraction of body bytes independent of the four observed late globals could rise from 15.6% to 60.0%. This [static count](layout.json) says nothing about when bodies are ready.

We first [deferred all integer constants](defer.patch) until final admission. The first streamed build differed from the reference executable in 202 bytes. We rejected it before timing a series. Replacing a load with a constant after lowering can miss transformations that the original builder makes while consuming that constant.

The [narrower experiment](stack-limit.patch) deferred only the stack limit in the frozen module. It used the final i64 value after checking function bodies and the other globals. All [18 builds](stack.json) reproduced the reference ELF. The same experimental binary and library ran all three modes. The stock binaries listed by the harness were unused.

| First batch by estimated weight | Median accepted functions | Median accepted bytes | Elapsed | Paired elapsed change | Instructions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Disabled | 0 | 0 | 0.967 s | — | — |
| Quarter | 9 | 203,772 | 1.016 s | +7.5% | +1.5% |
| Eighth | 173 | 434,418 | 1.015 s | +4.0% | +1.1% |

The early worker still has to validate a provisional module and wait for the final copy. The eighth-size batch won just one out of six comparisons. We kept both patches here as rejected experiments. A useful next test would validate and lower each body once from stable signatures, avoiding the extra module and barrier.

## Verification and reproduction

[Qualification](qualification.json) used the unprofiled fixed-point compiler at `9acf801`. The two conformance suites had zero unexpected failures, all 54 native checks passed, and 10,721 output comparisons matched. The unit suite ran 247 tests with two skips. This qualification used the Rust Wasmtime hosts for conformance and placed the FastCompile runner in the AOT host slot for unit tests. It supersedes a partial invocation stopped to supply the missing native test hosts. Paths and commands are omitted from the archived summary. The engine patch also passed its host tests and the native-required AOT suite. The [wtime PR](https://github.com/mewhhaha/wtime/pull/4) lists the checks.

We used Linux x86-64 on a Ryzen 7 7800X3D, Python 3.14.10, Rust 1.99.1, Rust 1.99.0 for engine tests, Clang 23 and Node 26.13.1. The Linux performance counter must allow counting user instructions. Start in this checkout. Set `GW` to the [unprofiled builder at 2d16f91](../aot-overlap/README.md#reproduce) and `WT` to a wtime checkout containing `21fc8ba`, using absolute paths. The optional builder applies [the patch](../../../../host/wtime-aot/cold/quick.patch) in a temporary directory. We checked the resulting six files against wtime commit `0251abddb8fbc06270ed52187176aa9607cce384`. Rust can embed temporary paths, so runner hashes may differ between builds.

```bash
export GOOSEW_DAEMON=0 RUSTUP_TOOLCHAIN=1.99.1
X=$(mktemp -d)
P="$PWD/bench/results/2026-12-12/cold-tiers"
mkdir "$X/frozen"
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' native stdlib |
  tar xf - -C "$X/frozen"
(cd "$X/frozen" && "$GW" selfhost/main.goose --stdlib stdlib --wasm-memory64 \
  --wasm-max-pages 4194304 -O2 -o "$X/check.wasm")
python3 -B selfhost/wasm-jobs/build.py --compiler "$GW" -o "$X/base.wasm"
cargo build --locked --release --manifest-path host/wtime-aot/Cargo.toml
cp host/wtime-aot/target/release/goose-wtime-aot "$X/stock"
python3 -B host/wtime-aot/cold/build.py --quick --check --wtime "$WT" -o "$X/verified"
python3 -B "$P/../aot-startup/check.py" "$GW" "$X/verified" "$X/base.wasm" "$X/checks.json"
python3 -B "$P/startup.py" "$X" > "$X/startup.json"
python3 -B "$P/bench.py" "$X" "$X/repeat.json" 8 standard,stock,base.wasm,2 quick,verified,base.wasm,2
WAIT=70 python3 -B "$P/bench.py" "$X" "$X/idle.json" 8 standard,stock,base.wasm,2 quick,verified,base.wasm,2
python3 -B "$P/examples.py" "$GW" "$X/stock" "$X/verified" "$X/examples.json"
python3 -B scripts/bootstrap.py --verify --build-dir "$X/native"
python3 -B "$P/controls.py" "$X" "$GW" "$X/native/bin/goosew" 4
python3 -B "$P/layout.py" "$X/check.wasm"
tar xf "$P/traces.tar.gz" -C "$X"
python3 -B "$P/analyze.py" "$X"
```

`WAIT` sets a time budget for finding quiet intervals. If it expires, the file can contain incomplete rounds. Require 16 records in eight complete pairs before comparing medians. To regenerate the coverage trace, instrument the pinned guest with `coverage.py base.wasm cover.wasm sizes.json`. Run the same two-job command with the regular runner and redirect standard output to `calls`. Apply `time.patch` to a separate copy of the pinned engine and capture standard error from three `WTIME_AOT_TIMINGS=1` runs of the uninstrumented guest with `--help` in `time1` through `time3`.

For the lifetime probes, run `replay.py` and `kinds.py` separately on fresh copies of the compiler sources. Build each serial guest with the same flags as `check.wasm` and run each on the frozen input with one job. Save stdout to `life.out` and `kind.out`, then run `count.py` on their directory. The split guest uses `stage_validation` and `compile_guest` from [prepare.py](../lifetime-workers/prepare.py) with this source tree and the AOT layout. Run `bench.py` for four rounds with `two,verified,base.wasm,2 four,verified,split.wasm,4 eight,verified,split.wasm,8`. Apply `traffic.patch` in a scratch runner to log packet sizes in separate invocations.

For the streaming experiment, follow the [archived instructions](../aot-stream/README.md#controls-and-reproduction) with Goose `acf4d2d`. Apply `stack-limit.patch` inside the unpacked wtime tree immediately after `wtime.patch` in the archived builder. Run `stream_build.py "$X" "$X/stack.json" 6 0 4 8`. The [broader patch](defer.patch) is an alternative experiment that fails the output check.
