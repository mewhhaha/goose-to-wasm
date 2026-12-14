# Can wtime compile the first batch while Goose emits the rest?

Keep the [current threaded driver](../../../../selfhost/aot-jobs/README.md). The prototype overlapped real x64 compiler work with Wasm emission, but we found no convincing improvement in a full compiler rebuild. All three streaming variants retired more instructions and used more peak memory. The patches here are a rejected experiment. No compiler, host or dependency pin uses them.

## What ran early

The native Goose driver normally finishes the entire Wasm module before wtime begins. In a preliminary run, emission took 97 ms and the wtime call took 860 ms. Even hiding the entire emission stage would save at most 97 ms in that run. Other compiler work runs concurrently.

The [Goose experiment](goose.patch) split parallel emission into two waves. It resolved the first group of functions against private copies of the signature, data and region tables. It sent a valid provisional module through the [in-process bridge](ffi.patch), with unreachable bodies for pending definitions. One worker ran [wtime validation, admission, initial SSA lowering and block parameter pruning](wtime.patch) while Goose generated the remaining functions. The parent still checked lifetimes. With eight requested jobs, the second wave used six emitters alongside the parent and the early worker. The early worker could still be finishing during final validation.

The complete module went through normal validation and admission. We stopped the early worker at the start of ordinary SSA lowering and checked the body bytes, function signatures, lowering context and global constants before reusing its work. Indirect calls were excluded. Whole-module inlining, effects, register allocation and machine code generation remained on the final path. This prototype targets only the frozen Linux x64 build and is unsuitable as a general API.

## Why little work survived

Goose learns the region count, table address and stack limit late. For example, a function can read global 10 for its stack limit. When wtime folds a provisional global into a constant, lowering that function early can bake in the wrong value. The final comparison found differences for globals 6, 8, 9 and 10. Large functions went first and often depended on those globals.

In [eight three-way rounds](series.json), the first strategy reused a median of **one** function. Skipping every function that accessed a global raised that to **211**, but those bodies totaled just 170,879 bytes in a 9,892,635-byte module. Both paths paid for the extra emission barrier, copied metadata, preliminary validation and duplicate resolution.

| Eight rounds | Median elapsed | Paired elapsed change | Faster | Instructions | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current driver | 1.669 s | — | — | — | — |
| First quarter by estimated weight | 1.838 s | +5.1% | 3/8 | +1.94% | +5.3% |
| First quarter, skip global accesses | 2.072 s | +14.4% | 3/8 | +0.86% | +5.5% |

[Reducing the first group to one eighth](small.json) kept 120 functions totaling 86,763 bytes. Against the same prototype with streaming disabled, it won 5/8 pairs with a median paired change of −2.8%. Separate medians were 1.762 s disabled and 1.780 s enabled. Instructions rose 0.60% and peak RSS rose 7.2%. Background load varied sharply, including a pair where the two builds saw about 12.3 and 14.1 other busy CPUs. The elapsed differences are too noisy to establish a gain.

In the [load-matched comparison](matched.json) against the current driver, the smaller batch won **3 of 7 pairs**. Median time went from **1.697 s to 1.739 s**. Paired medians rose 2.4% for elapsed time, 1.1% for CPU time, 0.43% for instructions and 6.8% for peak RSS. The [harness](matched.py) allowed 90 seconds to collect up to eight pairs. It started a pair only when at most 13 CPUs were busy in the preceding second. Both builds had to average at most 12 other busy CPUs, with a difference of at most one CPU within the pair. One pair was excluded and is retained in the file.

## What to try next

For a smaller change, test whether the one-shot driver can avoid creating incremental cache metadata that a fresh process never reads again. This would save only the bookkeeping portion of native compilation and would need to keep cache and resident modes intact. A larger redesign would let wtime consume each validated function once and carry unresolved global values into a later pass. That could make larger functions eligible and remove the second validation pass. It would also require a new validation interface and a way to preserve constant folding and deterministic output. Neither estimate has been measured here.

## Controls and reproduction

The Linux x86-64 host was a Ryzen 7 7800X3D with 16 logical CPUs. We used Clang 23.1.5, Rust 1.99.1 and Python 3.14.10. Each sample starts a fresh native driver with eight jobs, full optimization, Wasm64 and the in-process x64 backend. No training, compiler output cache or daemon. Timing includes loading source and writing the executable. Every timed executable matched the reference SHA-256 outside the timer. The [differential checks](checks.json) covered 11 cases with the first-quarter prototype. Its generated compiler also reproduced the reference Wasm64 module byte for byte.

Rows reverse order on alternate rounds. Percentages are medians of within-round changes. CPU is summed process CPU seconds, wall is elapsed seconds, RSS is peak KiB, and instruction counts include user-mode work on child threads. Other busy CPUs are estimated from system CPU ticks after subtracting the build's CPU time. The three-way comparison always ran the unfiltered prototype in the middle. Raw traces include phase timings in nanoseconds for Goose and milliseconds for wtime.

From Goose commit `5c945e97149ebdeb84ab85fb92403f2a48e3df50`, set `GW` to the [unprofiled bootstrap compiler](../aot-overlap/README.md#reproduce) and `WT` to the wtime checkout. Linux instruction counters must be accessible. The reference hash depends on the native instruction set. Use a fresh scratch directory.

```bash
export GOOSEW_DAEMON=0 RUSTUP_TOOLCHAIN=1.99.1
X="$(mktemp -d)"
P=bench/results/2026-12-12/aot-stream
mkdir "$X/w" "$X/frozen"
git -C "$WT" archive 2dc65a8183da132842d2317e9bb56d0d79fca216 \
  tools/wtime-aot crates Cargo.lock Cargo.toml rust-toolchain.toml | tar xf - -C "$X/w"
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' native stdlib |
  tar xf - -C "$X/frozen"
python3 -B selfhost/aot-jobs/build.py --compiler "$GW" -o "$X/stock"
python3 -B "$P/build.py" "$X" "$GW"
python3 -B "$P/stream_build.py" "$X" "$X/series.json" 8 stock 4 4s
python3 -B "$P/stream_build.py" "$X" "$X/small.json" 8 0 8s
python3 -B "$P/matched.py" "$X" "$X/matched.json"
cargo build --manifest-path host/wtime-aot-ffi/Cargo.toml --release --locked
GOOSE_STREAM=4 python3 -B selfhost/aot-jobs/check.py "$GW" \
  host/wtime-aot-ffi/target/release/libgoose_wtime_aot.so \
  "$X/lab/goosew-aot-jobs" "$X/checks.json" --source "$X/frozen"
```
