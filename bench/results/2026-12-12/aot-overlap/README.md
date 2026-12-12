# Starting native compilation during lifetime checks

The Linux x64 prototype cut the median self-build from **1.850 s to 1.470 s** with full `-O2`. It won all eight matched pairs. The median of the individual speedups was **1.24×**. The output was byte-identical to the standard build. This measures a native compiler **producing** an executable through wtime-aot. It says nothing about running the portable compiler inside wtime-aot.

A [separate comparison under heavier load](../aot-jobs/README.md) includes the one-process Goose worker.

The standard compiler remains unchanged. This experiment depends on Linux process isolation, a private build of the wtime library and a restricted set of driver options. We tested one large project on a busy machine. The result is still **470 ms above one second** under these conditions.

## What saved time

A [diagnostic Direct Wasm build](phases.json) spent 78 ms emitting Wasm and 485 ms checking lifetimes. Lifetime checks are included in the type-check time. Even hiding the entire 78 ms would have closed less than a tenth of the gap between the standard median and one second. Function offsets and other references become final only near the end of emission.

We tried handing batches of completed functions to wtime at that point. Goose workers decoded them through a synchronous callback while other workers finished packing. The decoder reused 2,913 bodies per build after matching the final bytes, offsets, features and limits. It still had to validate the module. Inlining and effect analysis use information from across the module, so this experiment only moved decoding earlier. It saved under 0.05% of instructions against the control and showed no consistent time benefit. We did **not** pipeline machine-code generation function by function.

The larger opportunity was to start both Wasm emission and native compilation while lifetime checks were still running.

1. After type checking, the compiler stops its worker pool. It checks that only one Linux task remains before calling `fork`. The two processes start with the same typed program, shared until either side changes a page.
2. The parent uses one job for lifetime checks and validation of thread globals. The child uses the other seven jobs to optimize, emit Wasm and call wtime at `-O2`. Across eight pairs the child entered wtime a median **434 ms before** the parent finished checking.
3. Before writing the executable, the child waits for the parent's approval over a socket. Failed checks or an output collision block publication. If the emitter needs a lifetime proof or speculative compilation fails, the parent can retry with the checked program. Coroutine and checkfree cases bypass speculation.

The prototype only attempts this path for eligible single builds with at least four jobs. The daemon, watch mode, compiler cache, profiles, debug output and external wtime CLI are outside this experiment. Failed speculation can do extra work. Small inputs may cost more than they save.

## Measurements

[Eight matched pairs and three exclusions](overlap1-pairs.json) used Linux x86-64 on a Ryzen 7 7800X3D with 16 logical CPUs. Each run started a fresh process, compiled the full source and wrote a standalone executable. There was no PGO, daemon, output cache, saved machine code or reduced optimization. Filesystem caches could remain warm. The eight-job budget applied to both builds.

| Median | Standard | Overlap |
| --- | ---: | ---: |
| Wall time from launch to exit | 1.850 s | 1.470 s |
| CPU time, including child processes | 6.318 s | 6.074 s |
| Retired user instructions | 41.436 billion | 39.952 billion |
| Other busy logical CPUs | 9.35 | 9.00 |
| Sampled peak proportional memory, separate runs | 1,098 MiB | 1,008 MiB |

We alternated order after each accepted pair. We estimated background load from system busy CPU time minus the build's CPU time, divided by elapsed time. Each accepted run had at most 12 other CPUs busy and each pair differed by at most one. Across all 11 attempts, overlap won 10. The median paired time reduction was 19.5% for the matched pairs. Ratios of the table medians give slightly different numbers. Timing traces are milliseconds from the split decision, except `decoded`, which counts bodies.

The [memory runs](memory.json) sampled proportional set size across the process tree about every 20 ms, three times per configuration. Shared pages count proportionally. Sampling can miss peaks. The per-process maximum RSS fields in timing logs cannot measure the combined peak.

### Choosing the split

These [four exploratory rounds](rounds.json) rotated and reversed run order without filtering for load. Use them to choose experiments. The matched pairs above are the speed comparison.

| Mode | Work | Median time | Billion instructions | Other CPUs |
| --- | --- | ---: | ---: | ---: |
| stock | Standard driver and library | 1.801 s | 41.432 | 9.26 |
| off | Experimental driver and library, both options off | 1.854 s | 41.433 | 9.40 |
| stream | Early decode only | 2.029 s | 41.417 | 10.06 |
| overlap2 | Two checking jobs, six for code generation | 1.514 s | 41.175 | 8.86 |
| both1 | One checking job, seven for generation and early decode | 1.470 s | 39.937 | 8.95 |
| overlap1 | One checking job, seven for generation | 1.448 s | 39.951 | 9.12 |

The [first two trials](screen.json) and [pilot](pilots.json) used the [original thread shutdown check](pilot.patch). Five of nine intended overlaps in the pilot fell back to serial compilation because detached parser threads were still exiting. The final version waits up to 40 times for 100 µs each and falls back if the process still has multiple tasks. Every overlap in the four rounds and all 11 paired attempts used the child result.

## Verification and limits

[Ten cases](checks.json) compared exit codes, stdout, stderr and output bytes across the standard, overlap, early decode and combined modes. They include lifetime, type and syntax errors, a same-spelling output collision, embedded input, an unsupported host import, a proof-dependent return, a coroutine, sorting and a 100-function call chain. Errors preserved the existing output. The call chain printed 4950. Use a distinct output directory. In a separate disposable test the standard compiler did not recognize an absolute output path as an alias of a relative input path.

Every timed native build matched the reference SHA-256 `7651dd93a2895569d333fc581d4c7bb97331b05ac5e55c6b8ad33b6a09bcc9aa`. We also [ran the resulting x64 compiler](selfbuild.json) on the frozen source with one job. Its 9,892,635-byte Wasm64 output matched a native reference byte for byte. The [standard compiler's qualification](../wtime-refresh/README.md#verification) is separate. This prototype has only the checks documented here.

## Reproduce

Use the repository root, an unprofiled native [bootstrap compiler](../wtime-refresh/README.md#reproduction) at `2d16f91` (SHA-256 `2e0b472013307def7a24eec6fe37f90b8cc86ac3a0461b42d57517b22abbc004`) and a wtime checkout containing `2dc65a8`. Set `GW` and `WT` to those paths. We used Clang 23.1.5, Rust 1.99.1 and Python 3.14.10. Timing requires access to Linux user instruction counters. The scripts enforce the recorded ELF hash. Because the library selects the native instruction set, other CPUs may produce a different reference executable.

[build.py](build.py) extracts the compiler at `95b22b5`, the same [frozen self-build input](../selfhost-speed/README.md) at `aeb051c`, and the engine into a fresh directory. It applies the [driver](driver.patch), [native bridge](probe.h), [publication callback](ffi.patch) and [decoder](decode.patch) changes to scratch copies. The checkouts stay untouched.

```bash
D="$PWD/bench/results/2026-12-12/aot-overlap"
X="$(mktemp -d "$HOME/goose-overlap.XXXXXXXX")/build"
python3 -B "$D/build.py" "$X" "$WT" "$GW"
python3 -B "$D/check.py" "$X"
python3 -B "$D/selfbuild.py" "$X"
python3 -B "$D/bench.py" "$X" rounds 4 stock off stream overlap2 both1 overlap1
python3 -B "$D/pairs.py" "$X" overlap1 8
python3 -B "$D/memory.py" "$X"
```

The pairing script stops accepting new work after five minutes. Check the number of completed pairs. To try the faster mode directly, run this after building.

```bash
(cd "$X/frozen" && unset WTIME_AOT_BIN && \
  GOOSEW_DAEMON=0 GOOSE_PROBE=overlap PROBE_CHECK_JOBS=1 \
  GOOSEW_WTIME_AOT_LIB="$X/ffi/target/release/libgoose_wtime_aot.so" \
  "$X/overlap" selfhost/main.goose --stdlib stdlib --wasm-memory64 \
  --wasm-max-pages 4194304 -O2 --jobs 8 --target aot-x64 -o "$X/goosew-x64")
sha256sum "$X/goosew-x64"
```

For a small follow-up, try the one-plus-seven split on other large projects and add a size threshold if process startup hurts smaller builds. A portable implementation would need an immutable typed program, separate checker and emitter state, and an explicit way to request proofs before publishing. That is a larger compiler change. It could preserve the overlap without a Linux process copy, but its cost and speed are unmeasured.
