# Blot2 compiler and host measurements after Snapshot 80

Five alternating pairs on the frozen 79.0k-line Blot2 compiler, eight jobs, direct Wasm64 at O0, on a shared Linux x64 host. Each pair built the same edit using separate warm compiler and incremental AOT caches, checked identical diagnostics, and compiled Fibonacci to identical bytes. The Wasm64 compiler module itself changed because its aggregate copies are now inline. The baseline was the unprofiled Snapshot 80 compiler and the AOT host built against wtime commit `c9eec1e`. Both compiler variants used Clang 23 at O2 without profile feedback. Each number is a wall-time median. Phase medians can come from different rounds. [Scalar runs](combined-scalar.json) · [Structural runs](combined-structural.json) · [Paired harness](compare.py)

| Blot2 edit | Compile to Wasm64 | Compile and run Blot2 to build Fibonacci |
|---|---:|---:|
| Scalar | 642 → 634 ms | 881 → 736 ms |
| Structural | 793 → 763 ms | 1,041 → 882 ms |

![End-to-end times for scalar and structural edits](turnaround.svg)

## Where the time changed

- **Wasm64 code generation.** In seven alternating scalar edits, changing only O0 aggregate copies reduced guest execution from 151.7 to 50.2 ms. Goose compilation took 567.5 and 567.7 ms respectively. Inlining only slice resolution produced a 149.5 ms guest time. The unedited Blot2 Wasm64 module grew from 8,473,856 to 9,290,428 bytes (+9.6%). The compiler keeps the shared slice resolver and uses the existing inline copy emitter for Wasm64. [Four-way comparison](guest2.json) · [Module sizes](module-size.json)
- **AOT hashing.** Hardware-dispatched SHA-256 reduced host-reported incremental compilation from 113.4 to 67.7 ms in five alternating fresh-process runs on identical Wasm inputs. Cache digests and the Fibonacci result stayed byte-identical. In a separate comparison with the updated compiler and host, keeping the host resident reduced scalar host wall time from 156 to 147 ms and structural from 162 to 135 ms. [Digest comparison](hosts.json) · [Resident comparison](resident.json) · [Pinned engine change](https://github.com/mewhhaha/wtime/commit/58fac262e258579772f3b4535919c4a6e9f5e458)
- **Checker bookkeeping.** In eleven rotating scalar edits with `--check`, the checker phase excluding lifetimes took 334.8 ms at baseline, 334.9 ms with the per-function effect lists alone, and 332.0 ms with the recursive backedge bitmap as well. Total check wall time was 508.7 and 501.1 ms for baseline and combined. The gain is small relative to run-to-run variation. [Three-compiler comparison](checker.json)
- **Idle watch.** Over eight seconds after startup with no edits, Linux watch CPU time fell from 0.68 to 0.06 seconds and logical reads fell from 466 to 59 MB. Local files retain a one-second verification pass. Uncovered files and remote filesystems continue to poll every 100 ms. These are process read counters, not physical disk traffic. [Baseline](idle-base.json) · [Updated](idle-fast.json)
- **Linux release packaging.** Training against the packaging runner's own libc and Clang produced a verified PGO executable on Ubuntu 24.04 from the frozen Snapshot 80 seed. Against the published v2026.4-11 Linux binary, five alternating pairs on identical sources took 2,236 → 2,188 ms for a cold compile and 710 → 650 ms for a scalar edit. This comparison holds compiler sources fixed and is separate from the code-change measurements above. [Cold](linux-cold.json) · [Scalar](linux-scalar.json) · [Ubuntu bootstrap receipt](linux-bootstrap.json)

## Verification

Full qualification passed with 199 unit tests, 54 native runtime checks, all three conformance configurations within their known gaps, and a fixed-point compiler. Two of 10,061 equivalence rows changed, both the C output for the self-hosted compiler, which embeds the native watch implementation. Both compilers exited successfully with identical diagnostics on those rows. [Qualification](qualification.json)

The typed-state and lifetime evaluator trials are archived with the overload regression case, fresh-output checks and paired timing data. [Experimental results](experiments/README.md)
