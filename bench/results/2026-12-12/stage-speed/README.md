# Reusing reference type information during lifetime checks

The compiler now classifies the same reference types once and reuses the result during a check. On a full self-build this reduced lifetime checking instructions by **10.9%** in a diagnostic Wasm compiler. Both two-job compilers saved **2.7%** in median paired elapsed time. The machine was busy enough that the precise timing effect is uncertain. This is a modest improvement toward the 10× goal.

## Cold builds

[All 60 trials](paired.json) started a fresh process, read the full compiler sources and wrote identical 9,889,200-byte Wasm64 output. Each build ran without a profile, daemon, cached engine code or cached compiler results. File system caches could stay warm. Both two-job configurations reported `worker_used` on every build.

We rotated the five modes and reversed the order of the two compilers each round. The time columns are six-run medians from process launch through exit, including writing stats. The percentage columns are medians of individual pair changes, so their signs can differ from comparing the two time columns. Negative means less time or fewer instructions. Nothing was filtered out.

| Compiler | Before | With cache | Paired time change | Faster builds | Paired instruction change |
| --- | ---: | ---: | ---: | ---: | ---: |
| wtime-aot, one job | 4.002 s | 3.958 s | -6.8% | 4/6 | -1.9% |
| wtime-aot, two jobs | 3.100 s | 2.978 s | -2.7% | 4/6 | -1.8% |
| V8, two jobs | 4.539 s | 4.422 s | -2.7% | 5/6 | -2.6% |
| Native, one job | 1.978 s | 1.874 s | -10.0% | 4/6 | -4.9% |
| Native, eight jobs | 1.614 s | 1.682 s | -0.3% | 3/6 | -5.4% |

Other work used a median of 14.1 logical CPUs out of 16 during these builds, ranging from 9.6 to 15.5. The [earlier chart](../self-compile/README.md) used a low-contention run with 1.73 background CPUs. Compare the new compiler with the controls in this table.

Every pair used fewer user-mode instructions with the cache. The measurement covers the launcher, compiler and all child threads, including engine startup. At eight native jobs the candidate won three pairs and its overall median time rose, so we found no clear elapsed-time benefit there. Peak process RSS increased in all six V8 pairs, by a median paired 2.5%, and in five of six two-job wtime-aot pairs, by a median paired 1.4%. This includes engine and compiler memory. The cache itself holds at most 2,048 descriptors and 65,536 retained type entries per checker.

## Where the work went

On a full compiler build, a reference can point through several other values. Each time the checker asks whether shrinking an array would invalidate a live reference, it walks those values. The types often repeat even as the live references change.

In four serial wtime-aot builds, 621 of 22,272 sampled guest instruction pointers landed in `life_held_into`, 622 in `life_shrink_array` and 917 in `wb_reuse_body`. These shares suggested a possible improvement of a few percent. The [writer experiment](writer/README.md) made native emission slower in most pairs and we dropped it.

The checker now reuses classifications for an immutable list of reference types and a target element. It still checks current contents, visibility and overlap on every walk. Only nonempty append-only lists with frozen types and prepared nodes qualify. Each checker has a private table of 2,048 slots, or 128 for small programs and validation workers. A collision replaces an entry. When storage would exceed 65,536 elements, the checker forgets the old entries and reuses the space. An individual larger walk can still use the original scratch array.

The [work probe](work.py) recorded [134,140 hits in 134,961 walks](work.txt). It reused 2,148,577 of 2,157,551 classifications (99.58%). The four columns are walks, types visited, hits and classifications reused.

## Counting instructions separately

We used [instrumented compiler copies](count.py) and a [diagnostic host](instructions.patch) to count Linux user-mode instructions on the current thread. The diagnostic host returns a hardware counter at each guest clock read. Each entry in the [two runs per version](instructions.json) is a count, even though the stats API normally reports nanoseconds. Instrumentation has a cost, so these numbers only compare equivalent probes.

| Scope | Before | After |
| --- | ---: | ---: |
| Checking held references | 1.537 billion | 0.530 billion |
| All lifetime checks | 9.255 billion | 8.248 billion |
| Wasm backend | 5.979 billion | 5.979 billion |

Checking held references is part of lifetime checking, which is already included in the type-checking interval. The 10.9% reduction in lifetime instructions saves about one billion instructions. A cold build also has to compile the Wasm compiler itself to machine code, run the other compiler phases and write the result.

## Correctness

The [logical fingerprint probe](fingerprints.py) uses the existing hashes of roots, cells, frames, effects and items with updated hook locations. The two instrumented compilers gave [identical state](fingerprints.txt) at all three pass starts, at 2,000 frames, after discovery and after validation. A third copy with a single slot and a 16-element reset threshold forced collisions and evictions. All three emitted the reference bytes and agreed at every checkpoint.

The [worker checks](checks.json) cover diagnostics, embedding files, thread functions, serial fallbacks and both engines rebuilding the worker-enabled compiler itself. The wtime-aot and V8 self-builds matched the native reference.

[Qualification](qualification.json) passed with an unprofiled fixed-point compiler, 54 native checks and no differences across 10,721 output comparisons. Default conformance passed 11,717 of 11,719 rows and memory64 passed 4,773 of 4,779. Both suites matched all known gaps. The unit suite ran 246 tests with seven skips.

## Where to look next

A smaller follow-up would be to skip building the per-shrink lookup table when only a few references are live. In the baseline probe just 7,686 of 309,701 queries repeated an earlier lookup. [Removing the table](no-asked.patch) in a disposable copy reduced lifetime instructions from 8,003,597,590 to 7,929,735,906 in a single full build. Both outputs matched. These two measurements used the counter host without the function probes, so compare only within this pair. A saving below 1% of lifetime instructions leaves little room for a threshold check and removing the table can penalize programs with many aliases. We kept the table.

A larger experiment would extend the existing body summaries and inert-node flags with a compact list of operations that can affect reference lifetimes, then reuse that list across discovery passes. A prototype could start with straight-line bodies and fall back to the existing walk for loops and calls. The potential gain comes from skipping repeated traversal of unaffected expressions. It would take considerably more work to preserve branch order, effects, and diagnostics. That design is unmeasured.

## Reproduction

The machine ran Linux on a Ryzen 7 7800X3D. Both measured native compilers were built at `-O2` with Clang 23.1.5 and no profile. The release host used Rust 1.99.1 and wtime `58fac262e258579772f3b4535919c4a6e9f5e458`. V8 14.6.202.34 ran under Node 26.13.1. The [harness](measure.py) requires Linux x86-64 user performance counters. It records SHA-256 digests for every compiler and the wtime-aot runner.

The base is `dd0e32d26c941c5f96382593bad116a940c5b91d`. Its standard compiler sources match the frozen input `0eed9a5485db7a77426656537a6be75a01aea4b2`. Both versions of each Wasm compiler are built by the same baseline native executable. Both two-job compilers use the same [optional worker code](../../../../selfhost/wasm-jobs/README.md) and host threads with private memories. V8 requires the experimental 16 GiB static layout. All five modes target the same 4,194,304-page memory64 output.

Run from the repository root with unprofiled baseline and candidate binaries. Use a fresh directory for each run.

```sh
D=bench/results/2026-12-12/stage-speed
HOST=host/wtime-aot/target/release/goose-wtime-aot
export GOOSEW_DAEMON=0
python3 -B "$D/measure.py" "$BASE" "$CANDIDATE" "$HOST" "$OUT" \
  --modes serial worker native v8 single
python3 -B selfhost/wasm-jobs/check.py "$BASE" "$OUT/after-worker.wasm" \
  "$OUT/after-v8.wasm" "$OUT/checks.json"
```

For the diagnostic counts, apply `instructions.patch` in a disposable checkout, build its release wtime-aot runner with Cargo and run `python3 -B "$D/count.py" "$BASE" "$COUNTER_HOST" "$OUT"`. For the state comparison, run `fingerprints.py` on separate copies of the baseline and candidate roots. For the work counts use `work.py` on another candidate copy. Each script edits only the copy it is given. Compile its `selfhost/main.goose` with the baseline and the same memory64 flags, then run that guest on `$OUT/frozen` with one job.
