# Snapshot 95 benchmarks · December 17, 2026

This comparison uses Linux x86-64 on a Ryzen 7 7800X3D with all 16 logical CPUs available. Both snapshots were built locally with Clang 23.1.5 and their own training profiles. The Snapshot 94 executable matches its [published build receipt](../../../../selfhost/results/2026-12-16/snapshot-94/bootstrap-default.json). See the [Snapshot 95 receipt](../../../../selfhost/results/2026-12-17/snapshot-95/bootstrap-default.json) and [input and tool hashes](pins.json).

Other processes were using the machine. The tables report medians, with ranges or raw samples for context. Small elapsed-time differences can reflect scheduling. Linux user-mode instruction counts include work in child threads and processes. Each comparison describes a separate workload.

## Checking large inputs

Ten fresh processes per version and case alternated launch order after a validation pass. The compiler received `--no-daemon --check --error-format=json`. Both versions returned the same diagnostics, including all 2,000 deprecation warnings. The imports case used four jobs. The others used one.

| Input | Snapshot 94, ms | Snapshot 95, ms | 94, million instructions | 95, million instructions | Instruction ratio, 94 / 95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2,000 warnings after 256 KiB of padding | 238.27 | 3.58 | 6,596.2 | 26.2 | 251.7× |
| 1,024 match arms | 272.52 | 3.02 | 1,808.5 | 19.4 | 93.4× |
| 256 fields in reverse order | 537.79 | 2.19 | 3,085.1 | 8.5 | 363.1× |
| 769 files with repeated imports | 416.74 | 20.87 | 11,494.7 | 125.2 | 91.8× |

[Samples](checks.json) · [Generated inputs and timing code](measure_release.py)

These inputs stress repeated source scans, interval checks, field lookup and import resolution. They are deliberately larger than the corresponding constructs in a typical program.

## Building the compiler

Both versions compiled the frozen [`aeb051c` sources](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba) with `-O2 --wasm-memory64 --wasm-max-pages 4194304 --jobs auto`. Two runs each used one warmup and eight rounds with balanced target and release order. The table and chart pool all 16 samples per configuration. Output hashes stayed constant within each configuration. Wasmtime and the native x64 binaries then rebuilt the same 9,892,635-byte reference module (`27b5d24d…`) with one job.

| Build | Snapshot 94, ms | Snapshot 95, ms | Time change | Instructions, 94 → 95 (billions) | Other CPUs busy, 94 → 95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 | 340.3 | 343.8 | +1.0% | 4.71 → 4.88 | 6.5 → 6.7 |
| In-process wtime-aot x64 | 938.2 | 1,027.0 | +9.5% | 34.57 → 34.74 | 8.7 → 9.4 |

The full builds did more work even though the stress cases improved. Direct Wasm64 used 3.5% more instructions and x64 used 0.5% more. Snapshot 95 took longer in eight of 16 Wasm64 pairs and 11 of 16 x64 pairs. The x64 median rose 12.5% in the first run and 1.6% in the repeat. Its pooled 9.5% increase is sensitive to background load.

The Snapshot 95 Clang driver compiled the same sources in three fresh directories per optimization level. Each build started with only the runtime object cached. Repeating the build reused all objects and linked again. Each of the twelve executables regenerated the reference Wasm64 bytes.

| Optimization | Program units | Runtime cached, s | Range, s | Other CPUs busy | Unchanged, s |
| --- | ---: | ---: | ---: | ---: | ---: |
| `-O0` | 63 | 1.90 | 1.88–2.60 | 5.0 | 0.50 |
| `-O2` | 64 | 10.07 | 9.38–10.18 | 4.3 | 0.67 |

The opening chart also uses the [separate upstream Goose v2026.6 and Clang run](../../2026-12-13/body-checks/front.json) on the same input. It took 260.51 s with a cached runtime and 1.8 other CPUs busy. Its timing came from a different load level. [First run](front-first.json) · [Repeat](front.json) · [Clang trials](selfbuild.json)

## Eight example programs

Each entry is the median of eight program medians, with six builds per program. The [interleaved run](interleaved.json) rotated the examples and compiler order with the runtime cached. The [cache run](cache.json) used separate working directories to check cold builds, cached runtimes and unchanged rebuilds. Native measurements end at linking. The harness verifies output and checks the object timestamps.

Snapshot 95 took **5.28 ms** for direct Wasm and **13.75 ms** for an executable via the standalone wtime-aot CLI. Node checked both snapshots’ Wasm output against the expected text. The driver checked every timed Wasm hash and ran the native executables.

| Clang build, ms | Snapshot 94 | Snapshot 95 | Time change | Upstream v2026.6 |
| --- | ---: | ---: | ---: | ---: |
| Interleaved, runtime cached | 169.94 | 165.51 | -2.6% | 90.12 |
| Empty cache | 421.96 | 410.83 | -2.6% | 526.21 |
| Runtime cached | 164.88 | 162.28 | -1.6% | 89.18 |
| Unchanged | 27.93 | 26.79 | -4.1% | 92.53 |

Together the eight Wasm modules went from 217,505 to 215,910 bytes (-0.7%). [Per-program sizes and SHA-256 digests](pins.json)

## Web host

Node v24.22.1 loaded both releases’ JavaScript hosts. They ran the same precompiled [queue guest](queue.goose), which pushes and drains 64,000 values and checks FIFO order. Each file test appended 2,048 blocks of 1 KiB and compared every output byte. The [eight paired trials](web.json) exclude the first run. These are Node measurements of the web host.

| Operation | Snapshot 94, ms | Snapshot 95, ms | Time change |
| --- | ---: | ---: | ---: |
| Local queue | 195.24 | 26.61 | -86.4% |
| Shared queue | 766.07 | 34.27 | -95.5% |
| MemoryFS append | 187.54 | 2.75 | -98.5% |

The older shared queue varied from 186 ms to 3,108 ms. Snapshot 95 ranged from 29 ms to 44 ms. The spread makes the precise speed ratio uncertain.

## Runtime kernels

Snapshot 95 only. The [full benchmark report](kernels.json.gz) includes five cold compilations per backend, seven runtime samples per combination and checksum validation. Timed regions follow two warmups in each process and exclude engine startup.

| Kernel | V8, ms | Wasmtime, ms | Native Clang, ms |
| --- | ---: | ---: | ---: |
| `array_updates` | 27.37 | 25.35 | 23.62 |
| `float_recurrence` | 46.93 | 32.62 | 38.10 |
| `integer_mod` | 49.91 | 36.19 | 26.77 |
| `recursive_fibonacci` | 25.42 | 49.03 | 18.53 |

## Reproduction

Use a full checkout at `v2026.6-6` with the [pinned Node and Wasmtime versions](../../../../toolchain.json), Python 3.14.10, Clang 23.1.5, Linux perf counters and access to the prior commits. Build the two snapshots with `python3 scripts/bootstrap.py --verify --cc clang-23` in separate checkouts. Set `OLD` to the absolute path of Snapshot 94’s `build/bin/goosew` and `UP` to the extracted upstream Goose v2026.6 distribution containing `goose` and `stdlib`. The measured Snapshot 94 binary came from the parent seed step and matched the original receipt byte for byte.

Use wtime v0.14.0 at `d318013ea4863676addffbe58f77108d2a53c314`. Set `AOT` to its release `wtime-aot` CLI and `LIB` to the release `libgoose_wtime_aot.so` built from this checkout’s [FFI adapter](../../../../host/wtime-aot-ffi/). The example driver uses the standalone CLI. The compiler comparison uses the library. Run in a disposable checkout because the commands replace the local measurements.

```sh
D=bench/results/2026-12-17/v2026.6-6
NEW=build/bin/goosew
export GOOSEW_DAEMON=0
unset GOOSEW_WTIME_AOT_LIB WTIME_AOT_BIN
python3 "$D/measure_release.py" "$OLD" "$NEW" "$UP" "$AOT" "$LIB" checks frozen clang examples
cp "$D/front.json" "$D/front-first.json"
python3 "$D/measure_release.py" "$OLD" "$NEW" "$UP" "$AOT" "$LIB" frozen
mkdir -p build/old-web
git archive v2026.6-5 host/web | tar xf - -C build/old-web
"$NEW" "$D/queue.goose" --stdlib stdlib-web -O2 -o build/queue.wasm
node "$D/web.mjs" build/old-web/host/web/index.js host/web/index.js build/queue.wasm > "$D/web.json"
python3 bench/benchmark.py --goose "$NEW" --cc clang --output-dir build/kernel95
```

The Python harness reuses the [instruction counter](../../2026-12-16/throughput/compare.py), [Clang self-build](../../2026-12-16/native-c/selfbuild.py) and [example driver](../../2026-12-16/native-c/driver.py). The archived charts can be checked without rerunning the benchmarks using `python3 bench/readme_charts.py --check`.
