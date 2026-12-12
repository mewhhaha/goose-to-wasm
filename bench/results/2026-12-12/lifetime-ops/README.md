# Replaying lifetime operations during compiler self-builds

**Keep the current checker.** The [prototype](slim.patch) cut visits to the void expression evaluator by 68%, yet reduced lifetime checking instructions by only 0.78%. A complete cold wtime-aot process executed about 0.03% fewer instructions. The timing results varied too much across configurations to justify maintaining a second implementation of discovery rules.

## Full compiler rebuilds

The [initial six serial pairs](initial.json) showed a 0.028% median paired reduction in instructions for the whole cold process. The candidate won four pairs on time. Its median was 3.026 s against 3.001 s for the baseline. This was too small and inconsistent to decide from elapsed times.

The [main comparison](results.json) rotates five configurations and reverses the order within each pair on alternate rounds. Every timed invocation uses a fresh process, reads the frozen source, checks it, optimizes it at `-O2` and writes the result. The host checks all 9,889,200 bytes outside the timer. Two-job builds must report an active worker. No build uses a daemon, profile or compiler output cache. Only the last row reuses engine machine code, primed in an untimed invocation for each guest.

The time columns are separate medians. Paired changes use the median of 100 × (replay / original − 1) within each pair. The two statistics can differ in sign. Instruction counts include user-mode engine work and child threads. Negative means less time or fewer instructions. We retained all trials.

| Compiler | Original | Replay | Paired time change | Faster builds | Paired instruction change |
| --- | ---: | ---: | ---: | ---: | ---: |
| wtime-aot, one job | 3.842 s | 3.880 s | +1.84% | 2/6 | -0.026% |
| wtime-aot, two jobs | 2.785 s | 2.795 s | -5.20% | 4/6 | -0.033% |
| V8, two jobs | 4.766 s | 5.325 s | +5.71% | 3/6 | +0.509% |
| Native, eight jobs | 1.811 s | 2.246 s | +6.05% | 3/6 | -0.157% |
| Prepared wtime-aot, one job | 3.915 s | 4.670 s | +22.46% | 1/6 | -0.300% |

Other work used a median of 14.1 logical CPUs out of 16 during the comparison, ranging from 5.9 to 15.5. The timing differences should be interpreted in light of that variability.

Two-job wtime-aot was the only configuration with a favorable median paired time. It used less total CPU time in all six pairs (median paired reduction 0.74%) but the separate elapsed medians were almost identical. V8 used more instructions in four pairs. Prepared wtime-aot took longer in five pairs and used 2.48% more peak process memory by the median paired ratio.

### What the engine adds

In serial wtime-aot, replay saved a median 62.2 million instructions per pair with engine code prepared, but only 13.8 million in cold processes. The difference suggests that translating and loading the larger guest consumes roughly 48 million extra instructions. This is an estimate from the two controls. The hardware counters cover the whole process and do not isolate the translator. Even avoiding all of that overhead leaves a saving of about 0.30% of prepared instructions.

## What ran

The original checker already marks expressions that have no lifetime effects and reuses summaries of calls. This experiment targets the remaining repeated syntax walks during discovery, the phase that finds which references a value might contain.

On the first visit to a void block the compiler builds a sequence of instructions specific to that block. It drops inert expressions, follows scalar initializers and preserves argument evaluation order for calls with known effects. It records nested scopes, branch boundaries and deferred work. The interpreter resolves cells and references in the current frame. The existing handlers still process loops, value-producing expressions and calls with dynamic effects. Validation retains its existing evaluation order and checks.

We tested three independent patches against the same source. The [first](v1.patch) compiled blocks separately. The [second](v2.patch) included nested blocks in the enclosing sequence. The [final prototype](slim.patch) also removed empty groups and per-statement resets of a temporary counter that only advances in validation. It generated 61,744 operations for 6,516 block entries and ran the sequences 29,768 times. The portable compiler grew by 7,661 bytes.

## What the counters showed

[Separate diagnostic builds](instructions.json) counted retired user-mode instructions on the compiler thread, using the [counter host](../stage-speed/instructions.patch). These are instruction counts, even where the compiler normally returns nanoseconds.

| Discovery implementation | Instructions for all lifetime checks | Change |
| --- | ---: | ---: |
| Existing checker | 8,003,597,871 | — |
| Separate blocks | 7,967,042,306 | −0.46% |
| Nested blocks | 7,952,591,570 | −0.64% |
| Compact sequences | 7,941,379,798 | −0.78% |

The [baseline](visits.txt) made 476,409 visits to 98,674 distinct expressions through `life_eval_void` during discovery. [Replay](slim-visits.txt) cut visits to 152,336. Some work moved to the value evaluator, whose visits rose from 451,747 to 457,786. Reducing dispatch work leaves the cost of the actual checks.

The [phase probe](phases.py) measured 3.21 billion instructions in discovery and 3.95 billion in validation. Discovery dropped to 3.15 billion and validation stayed at 3.95 billion. The [pass probe](passes.py) found that the original first pass used 2.90 billion instructions, the second 303 million and the third 7.65 million. Repeated visits within the first pass account for most of the savings. The probe also counts 31 million instructions building sequences, including the cost of the counter reads. The probes add overhead, so compare variants within a probe.

The two visit files have three columns. The first is the node kind plus 128 times the mode. Modes 0 and 1 count void evaluation, 2 and 3 value evaluation, 4 and 5 value blocks, and 6 and 7 loops. Even modes are discovery and odd modes are validation. The last two columns count visits and unique nodes.

## Correctness

The compact prototype [passed qualification](qualification.json) against the original compiler. The unprofiled bootstrap reached a fixed point. There were zero differences in 10,721 output comparisons. Default conformance passed 11,717 of 11,719 rows and memory64 passed 4,773 of 4,779. Both matched all known gaps. All 54 native checks passed and the unit suite ran 246 tests with seven skips.

The [logical state fingerprints](fingerprints.txt) matched at three pass starts, at 2,000 frames, after discovery and after validation. The [worker suite](checks.json) also verified diagnostics and fallbacks. V8 and wtime-aot both rebuilt the worker-enabled compiler byte for byte.

## What is worth trying next

A smaller test would fold the most common inert-call argument lists into existing node preparation. It could avoid a second syntax walk and a separate interpreter. Even removing the whole measured cost of building the sequences would recover about 31 million instructions, only 0.06% of a cold wtime-aot process. Sharing more logic with the existing evaluator would reduce maintenance risk. This variant is unmeasured.

The larger opportunity is to avoid repeating work inside stateful operations. A possible prototype would attach precise sets of cells and roots read by each validation region, extending the existing function summaries. A region could be reused when its inputs, visible bindings and pending effects are unchanged. The entire validation phase accounts for about half of lifetime instructions. Only a fraction of that could be reused. Proving that aliasing, writes, deferred code and diagnostic order cannot change makes this considerably harder. There is no measured speedup for that design.

## Run the experiment

To try the Wasm version with an existing baseline compiler, run this from the repository root with a fresh output directory. Set `BASE` to an absolute path to the unprofiled native compiler at the pinned base revision. The preparation step only uses the baseline compiler. It stages the patched sources in the output directory and leaves the checkout unchanged.

```sh
D=bench/results/2026-12-12/lifetime-ops
HOST="$PWD/host/wtime-aot/target/release/goose-wtime-aot"
OUT="$PWD/build/replay-test"
python3 -B "$D/compare.py" "$OUT" "$BASE" "$BASE" "$HOST" --step prepare
(
  cd "$OUT/frozen" || exit 1
  "$HOST" --memory-limit-mib 262144 --threads 8 "$OUT/slim-worker.wasm" -- \
    selfhost/main.goose --stdlib stdlib --wasm-memory64 --wasm-max-pages 4194304 \
    -O2 --jobs 2 -o "$OUT/rebuilt.wasm" && cmp "$OUT/frozen.wasm" "$OUT/rebuilt.wasm"
)
```

## Reproduction

[The harness](compare.py) pins the unmodified compiler to `e2f94310a4b0ef549cd4fb147383d7ca76588717` and the input to `0eed9a5485db7a77426656537a6be75a01aea4b2`. It applies the compact patch in a disposable copy. The same baseline native compiler builds both sets of Wasm guests. Both native executables use Clang 23.1.5 at `-O2` without a profile. The release host uses Rust 1.99.1 and wtime `58fac262e258579772f3b4535919c4a6e9f5e458`. Node 26.13.1 uses V8 14.6.202.34. The machine is a Linux Ryzen 7 7800X3D. The [worker build](../../../../selfhost/wasm-jobs/README.md) uses host threads and private instances. Only the V8 guest uses the experimental 16 GiB layout. Both engines emit the same large memory64 target.

Use fresh output directories, an unprofiled native baseline and a native candidate built from the same commit with `slim.patch` applied. The harness requires Linux x86-64 user performance counters and WABT.

```sh
D=bench/results/2026-12-12/lifetime-ops
HOST=host/wtime-aot/target/release/goose-wtime-aot
export GOOSEW_DAEMON=0
python3 -B "$D/compare.py" "$OUT" "$BASE" "$CANDIDATE" "$HOST"
python3 -B selfhost/wasm-jobs/check.py "$BASE" "$OUT/slim-worker.wasm" \
  "$OUT/slim-v8.wasm" "$OUT/checks.json"
```

For the independent diagnostic runs, build a second release host with the [counter patch](../stage-speed/instructions.patch) in a disposable checkout. Run `python3 -B "$D/diagnostics.py" "$DIAG" "$BASE" "$HOST" "$COUNTER_HOST"`. The [diagnostic script](diagnostics.py) builds disposable compiler copies for the [visit probe](visits.py), the [logical fingerprints](../stage-speed/fingerprints.py) and the phase and pass probes. The diagnostic host never runs the timed comparison.
