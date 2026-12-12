# Cold wtime-aot compiler startup

**Keep the regular runner as the default.** The [experimental cold runner](../../../../host/wtime-aot/README.md#experimental-cold-runner) used 17% fewer startup instructions and about 9% fewer instructions overall. On two-job self-builds it took 7.9% longer with all 16 logical CPUs available and 6.9% less time with four available in the [back-to-back comparison](#two-runner-checks). The machine was busy, and the timing differences were inconsistent across pairs.

## How much work changed

We ran the same two-job Wasm64 compiler with `--help` in fresh processes. This [startup control](startup.json) includes matching help output and a small amount of guest initialization. It avoids crediting the engine for work done by the Goose compiler on an input program.

| Retired user instructions | Regular host | Stock v0.12.0 | Short pass |
| --- | ---: | ---: | ---: |
| Startup control | 32.32 billion | 34.91 billion | 26.82 billion |
| Complete two-job rebuild | 52.60 billion | 55.46 billion | 47.77 billion |

The short pass removed about 5.50 billion startup instructions compared with the regular host. The full rebuild saved 4.83 billion, suggesting that running the generated machine code cost about 0.67 billion additional instructions. These are differences between independent measurements. Startup still accounts for about 56% of the new total.

## What the cold runner does

The engine's existing counting baseline and online promotion path exclude both Memory64 and the Store interface used by Goose. Enabling those paths would require changes to memory addressing, the calling convention and how optimized functions become available to independent worker instances.

The [experiment](wtime.patch) instead implements a shorter x64 optimization pass in wtime v0.12.0. The regular Store loader validates input before calling the x64 compiler, which validates the same bytes again. When the enabled features match exactly and the compiler will examine every function, the new path relies on that full x64 validation. It keeps the original path for restricted features, caches, profiles and custom layouts.

After inlining, the new pass removes unreachable code and redundant block parameters. It uses global value numbering to reuse calculations, then cleans up dead instructions. It leaves out expensive loop and vector passes. Every function still gets machine code before the guest starts. This works with Memory64, host threads and private memories without a training profile or any previous build.

## Choosing the pass

The [initial runs](trials.json) tested nine configurations twice, reversing the order. The [diagnostic patch](experiments.patch) uses separate switches for the duplicate validation pass and the reduced optimization schedule. Times varied too much to rank these configurations with two rounds. Counts below cover the entire two-job process, including the compiler and all its threads.

| Configuration | Billion instructions |
| --- | ---: |
| Original runner | 52.60 |
| Stock v0.12.0 | 55.46 |
| v0.12.0 with SpeedAndSize | 52.24 |
| Experimental engine with both validations and full optimization | 55.42 |
| Single validation and full optimization | 53.99 |
| Short pass only on functions without loops | 53.86 |
| Short pass only above 256 blocks | 48.87 |
| Short pass on all functions | 47.75 |
| Stock v0.12.0 with `--fast` | 59.65 |

Applying the shorter pass to large functions captured most of the benefit. The all-function version used less total CPU time than either alternative in [four follow-up rounds](focus.json). It also avoids maintaining a size threshold. [Thin LTO](thin_runs.json) left instruction counts nearly unchanged.

## Measurements

All builds used the same Linux Ryzen 7 7800X3D, Rust 1.99.1 release hosts and unprofiled native compiler built with Clang 23.1.5. We built the guests from `5e9fbc75eb873067b6c9c4d201793909dfd57691` and compiled the frozen sources at `0eed9a5485db7a77426656537a6be75a01aea4b2` at `-O2`. Each trial launched a fresh process, with no daemon, compiled engine cache or cached compiler output. Filesystem caches could remain warm. Every build wrote the same 9,889,200 bytes. The harness compared them after the timer and required `worker_used` on all two-job builds.

The [three-runner comparison](results.json) rotated the guest order and reversed the host order on alternate rounds. Other work occupied a median of 9.2 logical CPUs out of 16, ranging from 7.2 to 14.0. Separate medians and median within-round changes can disagree when the load varies. Negative changes mean less time or less work.

| Guest and host | Median elapsed | Paired elapsed change | Faster | Paired CPU time | Paired instructions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two jobs, regular | 3.107 s | — | — | — | — |
| Two jobs, stock v0.12.0 | 2.984 s | +3.43% | 2/6 | +9.55% | +5.44% |
| Two jobs, short pass | 2.607 s | +9.09% | 2/6 | −5.42% | −9.18% |
| One job, regular | 3.144 s | — | — | — | — |
| One job, stock v0.12.0 | 3.207 s | +2.01% | 2/6 | +8.81% | +5.40% |
| One job, short pass | 3.105 s | 0.00% | 3/6 | −7.28% | −8.87% |

### Two-runner checks

The stock release sat between the two runners in the first comparison. For a closer comparison we put them next to each other, alternating which ran first. We then repeated that test with both processes restricted to CPUs 0 through 3. Those are four distinct physical cores on this machine. Both experiments still use two compiler jobs and the same host-thread limit. The affinity setting also affects how many threads wtime can use for translation.

| Available CPUs | Regular | Short pass | Paired elapsed change | Faster | Translation time | Guest time | CPU time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [16](adjacent.json) | 2.574 s | 2.796 s | +7.89% | 3/8 | −5.11% | +14.47% | −6.61% |
| [4](four.json) | 3.348 s | 3.079 s | −6.89% | 4/6 | −16.09% | +0.52% | −8.03% |

The two absolute times are separate medians. Each change is the median of within-pair changes. Translation includes loading the compiled image. CPU time sums user and system time over threads. The short pass used less CPU time in all 14 pairs. Peak RSS fell by a median paired 1.06% and 0.59% respectively.

Background work occupied a median of 10.8 logical CPUs across the machine in both comparisons. The tests used affinity, without reserving exclusive cores. Results suggest that translation matters more when fewer CPUs are available. They do not establish a universal cutoff. We kept every trial.

## Next steps

The cheapest follow-up is to keep loop-invariant code motion in the short pass and measure the trade between translation time and guest time. The estimated 0.67 billion additional guest instructions amount to about 1.3% of the original full process. Recovering those instructions would leave little room for expensive loop analysis.

A larger engine change would add Memory64 and Store support to wtime's baseline compiler. It would also need a way to install optimized code during long guest computations with few host calls. The compiler and its worker have separate memories, so shared machine code would need to remain valid across instances. Halving the current startup work would save roughly 28% of the short runner's instructions before any cost from slower guest execution or promotion. This is a hypothetical upper bound for that scenario, and would still fall short of the 10× goal.

## Checks

The engine tests exercise malformed bodies, a disabled Memory64 feature, a Memory64 loop and an out-of-bounds trap. The [native engine suite](native-tests.txt) passed 262 tests with two ignored external fixtures, using Rust 1.99.0 and `WTIME_AOT_REQUIRE_NATIVE_TESTS=1 cargo +1.99.0 test --locked --manifest-path tools/wtime-aot/Cargo.toml` in the patched tree. These engine tests cover the existing backends. The two added tests select the new mode directly.

[Eight uncached compiler checks](checks.json) matched the native reference on output bytes, exit status and diagnostics. Both a build from a local checkout and a [fresh fetch with engine tests](rebuild.json) produced runners that rebuilt the frozen Wasm correctly. The host executable digests differ. The measurements identify the exact tested executable in each case.

[Full project qualification](qualification.json) used the experimental binary in the wtime-aot runner slot. Bootstrap verified a fixed point without a profile, both conformance suites matched known gaps, 54 native checks passed, 247 unit tests ran with seven skips and 10,721 compiler output comparisons matched. The ordinary conformance and compiler equivalence stages test the unchanged compiler. The worker checks and rebuilds exercise this runner directly.

## Reproduction

Use an unprofiled native `goosew` from the measured commit. Set `BASE` to its absolute path and `OUT` to a new absolute scratch directory. The Linux x86-64 harness needs access to retired user instruction counters. Use the [original experiment checkout](https://github.com/mewhhaha/goose-to-wasm/tree/5eae93e955855b9bc87c6c678087792ac7468ca0) for all scripts and host builds. Its [builder](https://github.com/mewhhaha/goose-to-wasm/blob/5eae93e955855b9bc87c6c678087792ac7468ca0/host/wtime-aot/cold/build.py) stages an isolated copy of wtime at the v0.12.0 tag, `627aaef5efbfff5e188bbeb0fe7940c724411dce`.

```sh
export GOOSEW_DAEMON=0
D=bench/results/2026-12-12/aot-startup
mkdir -p "$OUT/frozen" "$OUT/stock"
git archive 0eed9a5485db7a77426656537a6be75a01aea4b2 'selfhost/*.goose' native stdlib |
  tar xf - -C "$OUT/frozen"
git archive 5e9fbc7 host | tar xf - -C "$OUT/stock"
FLAGS='selfhost/main.goose --stdlib stdlib --wasm-memory64 --wasm-max-pages 4194304 -O2'
(cd "$OUT/frozen" && "$BASE" $FLAGS -o "$OUT/ref.wasm")
"$BASE" $FLAGS -o "$OUT/serial.wasm"
python3 -B selfhost/wasm-jobs/build.py --compiler "$BASE" -o "$OUT/worker.wasm"
cargo +1.99.1 build --release --locked --manifest-path host/wtime-aot/Cargo.toml
cp host/wtime-aot/target/release/goose-wtime-aot "$OUT/old"
patch -d "$OUT/stock" --fuzz=0 -p1 < "$D/update.patch"
cargo +1.99.1 build --release --locked --manifest-path "$OUT/stock/host/wtime-aot/Cargo.toml"
cp "$OUT/stock/host/wtime-aot/target/release/goose-wtime-aot" "$OUT/current"
python3 -B host/wtime-aot/cold/build.py --check -o "$OUT/cold"
python3 -B "$D/check.py" "$BASE" "$OUT/cold" "$OUT/worker.wasm" "$OUT/checks.json"
python3 -B "$D/startup.py" "$OUT" > "$OUT/startup.json"
python3 -B "$D/cold.py" "$OUT" results 6 old,current,cold worker serial
python3 -B "$D/cold.py" "$OUT" adjacent 8 old,cold worker
taskset -c 0-3 python3 -B "$D/cold.py" "$OUT" four 6 old,cold worker
```

For the early experiments, build a second copy of the stock v0.12.0 host with `OptLevel::SpeedAndSize` in place of `OptLevel::Speed` as `compact`. Build `mixed` against a disposable checkout of v0.12.0 with [the experimental patch](experiments.patch) applied at the wtime repository root. Set the dependency to the path of `tools/wtime-aot/host` in that copy. The harness selects the experimental modes by suffix. The Thin LTO controls use `CARGO_PROFILE_RELEASE_LTO=thin` when building the stock, compact and mixed versions.

```sh
python3 -B "$D/cold.py" "$OUT" trials 2 old,current,compact,mixed-double,mixed,mixed-straight,mixed-large,mixed-lean,current-fast worker
python3 -B "$D/cold.py" "$OUT" focus 4 old,mixed-large,mixed-lean worker
python3 -B "$D/cold.py" "$OUT" thin_runs 2 old,stock_lto,size_lto,mixed_lto-lean worker
```
