# Snapshot 81 | v2026.4-12

Linux release builds now train a Clang 23 profile on the packaging toolchain, verify the fixed point, and include the compiler digest and profile status in `build-info.json`. The compiler uses inline aggregate copies for direct Wasm64 at O0, uses the checker’s per-function effect lists and verifies changed Linux watch paths after filesystem events. The optional AOT host uses hardware-dispatched SHA-256 for its cache. [Code-change measurements and tradeoffs](../../../../bench/results/2026-11-29/snapshot80-followups/README.md)

## Release measurements

Five alternating pairs, frozen Blot2 source and standard library, eight jobs, direct Wasm64. Both compilers used locally trained Clang 23 PGO. Each compiler was paired with its corresponding AOT host built from the same upstream parent before or after the digest change. Every pair compared warnings and generated the same Fibonacci output. Each timing is the median after priming. Host load and executable hashes are in the raw files. [Cold O0](cold.json) · [Cold O2](cold-O2.json) · [Unchanged](unchanged.json) · [Scalar](scalar.json) · [Structural](structural.json)

| Workload | v2026.4-11 | v2026.4-12 |
|---|---:|---:|
| Cold O0 | 2,199.3 ms | 2,697.1 ms |
| Cold O2 | 2,144.1 ms | 2,065.4 ms |
| Unchanged, warm cache | 27.4 ms | 25.1 ms |
| Scalar edit | 637.9 ms | 699.7 ms |
| Structural edit | 760.9 ms | 805.1 ms |
| Scalar edit through Fibonacci output | 896.7 ms | 812.1 ms |
| Structural edit through Fibonacci output | 1,003.0 ms | 918.6 ms |

The build machine was shared, and individual wall times varied appreciably. The median within-pair differences in compile time were +11 ms cold O0, −7 ms scalar and +17 ms structural. The two end-to-end improvements were larger. In eleven additional pairs, cold O0 took 2,821 → 2,826 ms wall and 2,967 → 2,963 ms CPU. Scalar edits took 839 → 806 ms to compile and 1,139 → 948 ms through Fibonacci. [Cold repeat](repeat-cold.json) · [Scalar repeat](repeat-scalar.json)

In a separate five-round resident run, v2026.4-12 took 728 ms per scalar edit and 812 ms per structural edit. Every edit produced identical Wasm and diagnostics to a fresh compiler. [Watch runs](watch.json)

## Bootstrap and qualification

Two successive generations from Snapshot 80 generated identical C. Two independent bootstraps from the new frozen seed reproduced identical profiled executables. Training used four self-compilation workloads and four contract fixtures, with Blot2 reserved for measurement. [Default bootstrap](bootstrap-default.json) · [Explicit bootstrap](bootstrap-explicit.json)

Qualification passed in 228.2 seconds. The default, split-unit native and memory64 conformance suites had zero unexpected failures. All 54 native checks and 199 unit tests passed. Of 10,061 equivalence rows, two changed, both native C output for the compiler itself, which embeds the watch runtime. [Qualification](qualification.json)

## Published Linux downloads

Five alternating pairs on the public Linux x64 binaries, using the frozen inputs and eight-job configuration above. Each download ran with its corresponding optional AOT host for the Fibonacci rows. Every pair produced identical warnings and Fibonacci output. The installed v2026.4-12 executable matched the SHA-256 digest in the archive’s PGO build receipt. [Cold runs](download-cold.json) · [Scalar runs](download-scalar.json) · [Structural runs](download-structural.json) · [Published assets](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.4-12)

| Frozen Blot2 workload | v2026.4-11 download | v2026.4-12 download |
|---|---:|---:|
| Cold O0 compile | 1,741 ms | 1,685 ms |
| Scalar compile | 498 ms | 479 ms |
| Scalar edit through Fibonacci | 701 ms | 562 ms |
| Structural compile | 594 ms | 563 ms |
| Structural edit through Fibonacci | 805 ms | 645 ms |
