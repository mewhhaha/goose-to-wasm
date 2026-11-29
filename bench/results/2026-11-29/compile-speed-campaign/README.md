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

## Watch parsing and AOT execution

Watch retains one representative and an occurrence list per distinct identifier in a module. A build can copy unchanged token positions and update just the identifier IDs that moved. Five alternating revisions on a loaded host gave median parse times of 38.0 → 34.6 ms on scalar edits and 36.0 → 35.1 ms on structural edits. Whole-build variation was larger than the parse saving. Fresh and resident compilations produced matching Wasm and warnings at every revision. [Watch timings and machine loads](watch-identifiers.json)

A FIFO passed to `goose-wtime-aot --module-list` lets one host process run successive modules, with a fresh guest store for every request. Over five alternating sequences the host took **209.6 → 191.8 ms** after a scalar edit and **219.2 → 196.5 ms** after a structural edit, including compiling and executing Blot2 to build Fibonacci. Engine compilation took 58.6 → 39.8 ms and 67.3 → 49.4 ms respectively. The same host executable and optimization settings were used in both modes. Each sequence primed its own incremental cache. Every output matched. Resident wall time includes FIFO submission and polling the timing record at 0.5 ms intervals. [Host benchmark](host.py) · [Raw measurements](host-session.json) · [Qualification](qualification-watch-host.json)

![Fresh and resident host wall times](host-session.svg)

## Editor saves on Linux

The native compiler registers inotify watches before checking the recorded import and source probes. Both a filesystem event and the 100 ms timeout trigger content verification. The timeout covers missed notifications, unavailable watches, and changes on remote mounts. A source file replaced while the subscriptions are being installed is checked on the first scan.

In seven alternating Blot2 editor-save pairs the first read of the edited file moved from **65.4 to 4.0 ms**. The new Wasm output was ready in **537 ms**, versus **567 ms** with polling. Each watcher received edits by atomic rename at different offsets in the polling period. An independent inotify observer recorded the first open of the edited source. Each build matched fresh Wasm and diagnostics. On a busier five-pair run, first reads took 39.7 and 11.8 ms, and complete rebuilds took 624 and 769 ms. [Benchmark](notify.py) · [Seven pairs](watch-events.json) · [Five pairs under load](watch-events-loaded.json)

The native compiler also publishes lifetime summaries and delta logs by writing a temporary file and renaming it. A reader holding the previous file continues to see the complete previous revision. Portable Wasm continues verifying the cache checksum when it reads. The qualification passed bootstrap fixed point, both Wasm contract suites, split-unit native conformance, 54 native checks, and 198 unit tests. Two of 10,061 equivalence cases changed, both generated C for the compiler itself, which now calls the notification and atomic-write helpers. Program outputs and diagnostics matched across the suite. [Qualification](qualification-watch-events.json)

The separate checker, solver, and backend experiments and their patches are in the [experiment report](experiments/README.md).
