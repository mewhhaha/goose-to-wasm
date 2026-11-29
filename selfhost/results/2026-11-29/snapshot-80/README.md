# Snapshot 80 · v2026.4-11 · 2026-11-29

This release updates incremental lifetime summaries, reuses identifier spellings during watch builds, wakes the Linux watcher on editor saves and prepares reference-containing types in a single graph pass. The optional `goose-wtime-aot --module-list` runner reuses the host process across modules and creates fresh guest state for each run. [Implementation and measurements](../../../../bench/results/2026-11-29/compile-speed-campaign/README.md)

## Blot2 release comparison

Both native compiler binaries used Clang 23 profile feedback on Linux x64. Each median covers five alternating pairs on the same frozen 79.0k-line source and standard library, using eight jobs. The harness compared Wasm, diagnostics and the compiled Fibonacci output. The watch measurement runs in a separate process and starts when the suspended compiler resumes after an edit. The end-to-end rows include a fresh AOT host invocation with a warm incremental cache. One-minute load average for the one-shot pairs was 20.8 at the start and 11.4 at the end, and for watch it was 11.4 at the start and 10.1 at the end. [One-shot data](blot2-release.json) · [Watch data](blot2-watch.json)

| Frozen Blot2 workload | v2026.4-10 | v2026.4-11 | Change |
| --- | ---: | ---: | ---: |
| Cold Wasm64, `-O0` | 1,992.6 ms | 1,954.0 ms | -1.9% |
| Cold Wasm64, `-O2` | 2,089.4 ms | 2,057.5 ms | -1.5% |
| Unchanged, warm cache | 18.2 ms | 18.3 ms | +0.4% |
| Scalar edit | 556.2 ms | 541.1 ms | -2.7% |
| Structural edit | 750.1 ms | 643.1 ms | -14.3% |
| Scalar edit, watch | 448.5 ms | 424.8 ms | -5.3% |
| Structural edit, watch | 591.5 ms | 503.4 ms | -14.9% |
| Scalar edit through Fibonacci output | 777.1 ms | 755.7 ms | -2.7% |
| Structural edit through Fibonacci output | 978.0 ms | 868.8 ms | -11.2% |

![Paired Blot2 scalar and structural rebuild times on v2026.4-10 and v2026.4-11](blot2-edits.svg)

## Bootstrap and qualification

Snapshot 79 built the updated compiler from Goose sources. Two further generations produced identical C. The default and explicit invocations of `scripts/bootstrap.py --verify` independently rebuilt the frozen seed without a build cache. Both matched the checked-in sources, used the Clang 23 profile and produced the same executable. [Default bootstrap](bootstrap-default.json) · [Explicit bootstrap](bootstrap-explicit.json)

| Artifact | SHA-256 |
| --- | --- |
| Fixed-point C | `bbf4fa98f4e776d74de63a4552c738aa5b8f1720e1633e34163904d0031e2434` |
| Compressed seed | `948a1735d12438e54d3df6d9b3e19c0be191a67b7006c09e7d61870ed4607058` |
| Frozen sources | `f5c3e947310205c513fe54eb9dd88db1f801acde9279243105d5049671d424aa` |
| Clang 23 profile | `ebc0ae57762d6777a6de8442d35da2a64c1b5c89ff57ddec0de6b2c83e89d0d5` |
| Profiled compiler | `2fe33c880d9472870bcd28f3944cbec2f2dad52a98753153d6f24a958103164e` |
| Unprofiled compiler | `5f32a93e42246efcad1f7d42c32b048d7da8bb4491410d2c1966a8035a5f0e73` |

Profile training used the fixed-point C with Clang 23 instrumentation and an `_Exit` wrapper to flush counters. It covered native, Wasm64, bundled Wasm64 and check-only self-compilation, plus four contract fixtures weighted 32 each. Blot2 was reserved for measurement.

Qualification passed in 211.7 s with zero unexpected conformance failures. Results were 10,790 of 10,801 default, 6,015 of 6,022 split-unit native and 4,771 of 4,779 memory64. All 54 native checks and 199 unit tests passed. Of 10,061 output comparisons against v2026.4-10, the two changes were generated C for the compiler itself at `-O0` and `-O2`, which now references the new watch and cache helpers. All Wasm and diagnostic cases matched. [Qualification summary](qualification.json)
