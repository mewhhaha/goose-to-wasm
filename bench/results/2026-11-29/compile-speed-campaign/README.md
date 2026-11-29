# Blot2 structural rebuilds

Recording pending global shrink checks in cached lifetime summaries cut structural edit-to-Wasm time by 70 ms in a fresh compiler process and 102 ms in watch mode. The cache rechecks pending obligations against the final global bindings. If a cached obligation fails, the compiler repeats the analysis to report the original source location. A checksummed delta tied to its base file records changed summaries. Watch sessions can reuse the decoded base and deltas.

| Frozen Blot2, eight jobs | Snapshot 79 | Revised cache |
|---|---:|---:|
| Cold Wasm64, O0 | 1,658 ms | 1,676 ms |
| Cold Wasm64, O2 | 1,729 ms | 1,716 ms |
| Cache prime, O0 | 1,763 ms | 1,743 ms |
| Unchanged, four warnings | 16.7 ms | 16.8 ms |
| Scalar edit, O0 | 466 ms | 467 ms |
| Structural edit, O0 | 657 ms | 587 ms |
| Scalar edit, watch | 394 ms | 410 ms |
| Structural edit, watch | 575 ms | 473 ms |
| Structural edit through native AOT and compiling Fibonacci | 863 ms | 797 ms |

![Matched Blot2 rebuild times](structural.svg)

Both compilers were built with Clang 23 at O2 without profile feedback. Each entry is a median over five paired revisions. Compiler, host, source and standard-library SHA-256 digests and machine load are in the [one-shot timings](batchA-one-shot.json) and [watch timings](batchA-watch.json). The one-shot harness compared Wasm, rendered warnings and Fibonacci output across variants. The watch harness compared Wasm at each revision. Run the existing [one-shot](../blot2-rebuilds/measure.py) and [watch](../blot2-rebuilds/watch.py) harnesses with both compilers and the frozen standard library. The [separate installed release measurements](../blot2-rebuilds/README.md) used PGO.

The structural edit's one-shot lifetime phase fell from 234 to 157 ms. The full qualification passed in 149 seconds. All 10,061 equivalence outputs matched the release. Conformance had only the recorded gaps. A regression test covers a later global binding that invalidates a previously safe shrink, and a damaged delta. The instrumented compilers also agreed at every cold discovery pass, validation, and exported provenance on frozen Blot2 and the compiler source input. [Qualification](qualification.json) · [State fingerprints](lifetime-state.json) · [Instrumentation for source copies](fingerprint.py)
