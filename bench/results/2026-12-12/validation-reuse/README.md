# Reusing array shrink checks during a compiler rebuild

The two-job compiler running on **cold wtime-aot finished sooner in all six pairs**. Its median paired time fell 2.94%, while peak memory rose 1.57%. V8 took 3.94% longer by the same paired measure. The change reduces validation instructions by 13.4% and all lifetime checking instructions by 6.6%. Engine startup and the rest of the compiler limit the effect on a complete build.

## Rebuilding the compiler

[All 48 measured builds](results.json) started fresh processes, read the full frozen source tree and emitted identical 9,889,200-byte Wasm64 files. Every two-job build reported an active worker. We used no profile, daemon or compiler output cache. Only the prepared control reuses machine code for the compiler itself, primed in an untimed invocation per guest.

The first two time columns are separate medians. Changes are medians of the six within-pair percentage changes. We rotated the modes, reversed the order of the compilers each round and kept every result. The host checks output bytes outside the timer. User instruction counts include the engine and child threads. RSS is peak resident process memory.

| Compiler | Original | Reuse | Paired time | Faster | Instructions | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cold wtime-aot, two jobs | 2.731 s | 2.608 s | −2.94% | 6/6 | −1.01% | +1.57% |
| Cold wtime-aot, one job | 3.800 s | 3.845 s | −3.25% | 3/6 | −1.02% | +1.09% |
| V8, two jobs | 3.144 s | 3.408 s | +3.94% | 2/6 | −0.90% | +0.33% |
| Prepared wtime-aot, one job | 3.566 s | 3.214 s | −8.64% | 5/6 | −2.55% | +0.04% |

Other work occupied a median of 13.6 logical CPUs out of 16, ranging from 5.9 to 15.5. Treat the size of the elapsed changes as uncertain. The one-job cold timing was inconclusive. The two-job wtime-aot build used less CPU time in five pairs and fewer instructions in all six. Its higher peak RSS in all six pairs is a cost of this run. The change in table size alone does not explain that difference.

## What repeated

The original compiler already checked each of 2,965 distinct class call targets only once in 19,574 validation calls. The repeated work happened when applying those calls' effects. Shrinking an array can invalidate references to its elements. The checker must decide which references can still be read and whether they point into that array.

The [serial trace](counts.json) recorded 129,223 queries. After the existing shortcuts, 100,603 still scanned holders. In 57,923 scans we had seen the same frame, activation, array, type and reference growth counters before. The current cache entry still matched those inputs in 51,985 scans. What changed was which code could run next.

| Work on the frozen input | Original | Reuse |
| --- | ---: | ---: |
| Full scans with a changed continuation and matching state | 51,985 | 3,224 |
| All full scans | 100,603 | 51,842 |
| Holder visits in full scans | 379,107 | 200,885 |
| Validation instructions | 3,949,304,573 | 3,420,024,293 |
| All lifetime instructions | 8,003,598,835 | 7,473,908,893 |

The [first version](v1.patch) records which holders a successful scan omitted because the rest of that branch did not read them. At a different branch in the same activation, the checker verifies that those holders are still unused. The existing growth counters guard against a new holder or changed references. More than one omitted local or an incomplete global filter disables this extra shortcut. A single word can represent up to 64 global holders. When more are present the original paths remain available. Expression holds, effects and separate global checks still run.

The [measured version](slim.patch) also computes both hashes of reachable code in one pass. Before adding each reachable entry it saves the previous hash, so the last saved value covers everything except the innermost entry. The compiler still keeps its original fallbacks. Each of the 4,096 existing cache slots gains two 64-bit fields, or 64 KiB per allocated table. The serial compiler Wasm shrank by 991 bytes.

[Diagnostic counts](instructions.json) come from independent serial rebuilds. The initial reuse change saved 496 million lifetime instructions. Computing both hashes together saved about 34 million more. The intermediate v2 measurement predates the final conservative handling of missing global indices and the empty global set. Phase probes and whole-pass measurements use separate compiler builds. The [counter host](../stage-speed/instructions.patch) reads user instructions on the compiler thread whenever the guest requests a timestamp. These values measure work, not elapsed time.

## Correctness

The [six logical fingerprints](fingerprints.txt) match at all sampled points, including the final checked state. [Worker checks](checks.json) compare diagnostics and output bytes on wtime-aot and V8 with the baseline native compiler, including self-builds and single-job fallbacks. The [branch tests](../../../../tests/test_holder_walks.py) exercise a reference read only in the second branch, once as a local and once as a global accessed after shrinking through a parameter.

A [separate comparison](branches.py) varied the number of global holders (1, 63, 64, 65 and 72), local holders (0, 1 and 2), the array passed in and which reference the second branch reads. Both compilers [accepted 30 and rejected 50](branches.json) with identical exit status, stdout and stderr. Reproduce with `python3 branches.py BASE CANDIDATE` from this directory.

The [initial qualification](initial-qualification.json) had one failure in `test_watch_recovers_and_reuses_unchanged_modules`. In 20 isolated runs of the unchanged test per binary, the original failed four times and the candidate twice. A separate diagnostic run caught the original watcher reporting a missing `main` when the test appended a newline by rewriting the source. This is consistent with reading the file between truncation and the completed write. With atomic replacement in the diagnostic harness both binaries passed 20 of 20. The watcher and test remain unchanged.

[Full qualification](qualification.json) passed on the same binary after the rerun. Both conformance suites matched their known gaps, 54 native checks passed, the unit suite ran 247 tests with seven skips and all 10,721 equivalence comparisons matched. Bootstrap reached a fixed point without a profile. The rerun reused verified bootstrap binaries with identical hashes.

## Remaining work

A larger local record would add checks and space to every entry. Only 3,224 scans remain in the changed-continuation group. At the observed average saving per avoided scan, eliminating all of them would save about 33 million instructions, roughly 0.06% of a cold build. That estimate assumes similar costs, even though the remaining scans visit more holders on average.

The larger opportunity is in wtime-aot itself. The one-job cold and prepared controls differ by about 31.5 billion instructions, roughly 60% of the cold process. This difference includes engine loading and compilation. A separate experiment could measure translation costs by function and use a cheaper first pass for infrequently executed code, with full optimization on demand. Saving even a tenth of the difference would mean about 6% fewer cold instructions before accounting for any slower guest execution. This is an estimate. It requires engine work and a check for stalls when execution first reaches a function.

## Reproduction

The original compiler is `b89e7f330d55c9962adb20c4772101b66575433a`. Both versions compile a frozen tree at `0eed9a5485db7a77426656537a6be75a01aea4b2`. The unprofiled baseline native binary builds both sets of guests. The harness archives the compiler sources and applies the measured patch to a separate copy. Its `slim` column denotes reuse. The [two-job compiler](../../../../selfhost/wasm-jobs/README.md) uses host threads and private instances. Only the V8 guest uses the experimental 16 GiB layout. Both engines produce the same memory64 target with a maximum of 4,194,304 pages.

We used Linux on a Ryzen 7 7800X3D, Clang 23.1.5 at `-O2`, Rust 1.99.1, wtime `58fac262e258579772f3b4535919c4a6e9f5e458` and Node 26.13.1 with V8 14.6.202.34. Use a fresh output directory, WABT and Linux x86-64 user performance counters. Set BASE and CANDIDATE to absolute paths to the unprofiled native binaries. Use the release build of the runner.

```sh
D=bench/results/2026-12-12/validation-reuse
HOST=host/wtime-aot/target/release/goose-wtime-aot
export GOOSEW_DAEMON=0
python3 -B "$D/run_pairs.py" prepare "$OUT" "$BASE" "$CANDIDATE" "$HOST" 6
python3 -B selfhost/wasm-jobs/check.py "$BASE" "$OUT/slim-worker.wasm" \
  "$OUT/slim-v8.wasm" "$OUT/checks.json"
python3 -B "$D/run_pairs.py" time "$OUT" "$BASE" "$CANDIDATE" "$HOST" 6 worker serial v8 prepared
```

For the independent diagnostic runs, make fresh copies of `$OUT/base` and `$OUT/slim`. Run each probe on its own copy with `python3 PROBE.py COPY`. Use [probe.py](probe.py) on the original and [misses.py](misses.py) on both. Compile each copy from its root and run the resulting guest on the frozen tree. Save the three stdout logs in that order and pass them to [count.py](count.py). For the state comparison use [fingerprints.py](../stage-speed/fingerprints.py) and compare stderr. Use the [phase probe](../lifetime-ops/phases.py) and the separate counter host for instruction counts. The [v2 delta](v2-from-final.patch) applies to a fresh copy of the measured version.

```sh
FLAGS='selfhost/main.goose --stdlib stdlib --wasm-memory64 --wasm-max-pages 4194304 -O2'
(cd "$COPY" && "$BASE" $FLAGS -o "$OUT/probe.wasm")
(cd "$OUT/frozen" && "$COUNTER_HOST" --memory-limit-mib 262144 "$OUT/probe.wasm" -- \
  $FLAGS --jobs 1 --wasm-stats "$OUT/stats.json" -o "$OUT/rebuilt.wasm")
cmp "$OUT/frozen.wasm" "$OUT/rebuilt.wasm"
```
