# Independent builds on V8 and compiler front-end costs

[Process times for the release configuration](batch-release.json) · [64 builds](batch-debug.json) · [Development configuration](batch.json) · [Single builds and edits](repeat.json) · [Lifetime checkpoints](fingerprints.json)

## Multiple programs in one Node process

Each row measures elapsed time from launching Node to the last process exiting, including compiler startup, file I/O and code generation. Each arm ran the same compiler module. The single-job arm ran the existing Node CLI once per job. The batch arm passed the same argument vectors in a JSON array to one invocation of [the runner](../../../../docs/TARGET.md#building-several-programs-on-v8). Only V8's compiled module is shared. Each job gets a new Wasm instance and does its own parsing, checking and code generation. Neither arm uses a Goose output cache.

| Compiler | Builds | Separate launches (ms) | Batch (ms) | Speedup |
| --- | ---: | ---: | ---: | ---: |
| Release | 8 | 3,998.1 | 819.9 | 4.88× |
| Release | 32 | 8,809.8 | 983.5 | 8.96× |
| Release with debug jobs | 64 | 17,486.6 | 1,319.7 | 13.25× |
| Development | 8 | 1,546.5 | 340.7 | 4.54× |
| Development | 32 | 6,030.7 | 727.6 | 8.29× |

The batch sizes were timed in separate runs under changing system load. Compare the two arms within each row. The eight jobs compile `maze`, `sorting`, `sieve`, `life`, `sudoku`, `squares`, `vm` and `tour` to wasm32 at `-O0`. The 32 jobs compile those programs to both memory widths at both `-O0` and `-O2`. The 64-job run adds the same 32 configurations with `--debug`. The release configuration uses the workflow's `-O2` and 65,536-page limit. The development compiler uses `-O0` and region statistics. Times are medians of three trials with alternating order and empty output directories. Every output digest and the concatenated diagnostics matched the native reference. The launch savings depend on batch size. A single build still pays startup costs.

## Single builds

All pairs below show main at `3be78b8` followed by the candidate, on a Ryzen 7 7800X3D with Linux, Clang 23 unprofiled `-O2`, Node 26.13.1 and the wtime hosts used for the [prior engine measurements](../wasm-publication-elision/README.md). Both native compilers reached a bootstrap fixed point. The examples, standard library and self-compilation workload come from the same Git archive. The baseline native compiler built both hosted modules from their respective sources.

| Input | Repeat (ms) | Under load (ms) | Under load speedup | Under load minor faults |
| --- | ---: | ---: | ---: | ---: |
| maze | 8.08 → 8.08 | 16.47 → 15.76 | 1.05× | 1,251 → 1,250 |
| sorting | 15.06 → 11.84 | 24.78 → 18.05 | 1.37× | 3,840 → 1,849 |
| sieve | 4.69 → 4.72 | 9.58 → 13.37 | 0.72× | 881 → 881 |
| life | 5.02 → 4.92 | 14.63 → 15.04 | 0.97× | 908 → 908 |
| sudoku | 4.66 → 4.80 | 11.43 → 12.19 | 0.94× | 906 → 906 |
| squares | 2.78 → 2.88 | 3.89 → 3.94 | 0.99× | 422 → 423 |
| vm | 6.51 → 6.53 | 11.06 → 9.74 | 1.14× | 933 → 932 |
| tour | 6.16 → 6.10 | 9.83 → 8.75 | 1.12× | 1,039 → 1,039 |
| null-sorting | 14.94 → 15.03 | 24.00 → 24.07 | 1.00× | 3,919 → 3,919 |
| selfhost | 1,175.04 → 1,069.09 | 1,479.72 → 1,485.26 | 1.00× | 71,902 → 71,984 |

The one-minute load average rose from 25.8 to 39.3 on a 16-thread machine during the [first run](results.json). Other builds were active. The [serial repeat](native-repeat.json) and the [full repeat used for the chart](repeat.json) ran after contention dropped. The table shows both full runs. For example, `sieve` took 7.53 → 7.52 ms of CPU time during the first run despite its wall-time increase. The separate serial repeat recorded 5.60 → 5.55 ms elapsed. All numbers are shown to make that variability visible.

The native compiler produces Direct Wasm at `-O2`. We pinned the examples to one CPU, warmed the filesystem once per compiler and recorded 20 runs per arm. The null control used the base compiler for both arms. Self-compilation used the frozen compiler sources, memory64, eight jobs and six runs per arm. Each native row records elapsed nanoseconds and, separately, CPU seconds, peak RSS in KiB and minor page faults from Linux wait4. RSS includes the process's pre-exec high-water mark, so small values have a floor.

| Engine | Program | Compiler at -O0 | Compiler at -O2 |
| --- | ---: | ---: | ---: |
| V8 | maze | 126.80 → 125.38 | 227.51 → 211.65 |
| V8 | sorting | 158.50 → 160.85 | 250.00 → 240.00 |
| wtime | maze | 619.73 → 496.64 | 679.11 → 651.53 |
| wtime | sorting | 1,246.99 → 1,108.78 | 1,387.37 → 1,322.17 |
| wtime-aot | maze | 14.62 → 15.56 | 13.59 → 13.64 |
| wtime-aot | sorting | 23.25 → 20.95 | 22.74 → 21.10 |

Hosted and edit numbers below come from the full repeat. Hosted numbers are median guest milliseconds for new instances compiling to wasm32 at `-O0`. The column headings give the compiler's optimization level. We used eight alternating samples per arm on V8 and wtime-aot, four on interpreted wtime, and single smoke samples for four more examples. AOT starts with compiled host artifacts. Each module has region statistics enabled and a 4 GiB limit. Native and hosted output bytes were checked against the baseline. Single-run differences and small fluctuations on this shared machine are inconclusive.

The development compiler took longer on `maze` under wtime-aot in both short runs. A [50-pair follow-up](aot-maze.json) using the same two modules, warm AOT artifacts and alternating order measured 13.02 → 13.17 ms with 22 candidate wins. The apparent slowdown shrank from about 6% to 1%. This case shows no reliable speedup. To repeat it, run the level-zero AOT `maze` loop in `measure.py` for 50 rounds.

## Edits

| Engine | Before (ms) | After (ms) | Speedup |
| --- | ---: | ---: | ---: |
| V8 | 55.97 | 5.66 | 9.88× |
| wtime | 238.31 | 144.27 | 1.65× |
| wtime-aot | Data region exhausted | 3.32 | — |

These are medians from 15 distinct edits to `maze` under `--watch` with the development compiler. We changed a terrain cost after 19, 47, 73, 113 and 181 ms in rotation. Timing starts at atomic save and ends when the entire file matches the expected cold build, checked every 0.2 ms. The result includes detection time. Polling responds faster during bursts, costs extra file reads and backs off to 100 ms while idle. Native event-driven watching keeps its previous behavior. Hosted watches now use in-memory state by default, avoiding a read of the host executable for the implicit disk cache. Explicit `--cache-dir` behavior is unchanged.

## Why these changes

- The lexer now counts lines while skipping deferred function bodies, removing a second walk over each skipped body. Focused wtime probes put parsing near 145 ms versus 160 ms on these examples. Ten paired diagnostics covering nested comments, strings, escapes, LF, CRLF and malformed input matched.
- At 8,192 syntax nodes, the lifetime checker used to initialize tables sized for large programs. At 9,737 nodes in the `-O0` probe, `sorting` already crossed that threshold. Keeping smaller tables until 32,768 nodes cut the lifetime phase from about 5.5 to 3.6 ms on wtime-aot. Reducing five other memo tables gave little additional benefit on `sorting` and a slower `maze` probe, so those changes were dropped. Lookup misses always recompute.
- A portable compiler snapshot with pre-parsed standard-library declarations would require versioning and invalidation on source and import changes. This would be a larger change than the lexer edit. Even eliminating the entire 145 ms parse on a roughly 900 ms interpreted build would yield only about 1.2×. Reaching 10× on an isolated invocation would require removing 90% of the entire runtime across several phases.

## Verification and reproduction

The [qualification summary](qualification.json) records 11,717 of 11,719 default contracts and 4,773 of 4,779 memory64 contracts passing, with zero unexpected failures. All 54 native checks passed and all 10,721 equivalence comparisons matched. The unit suite ran 245 tests with 18 skips. The nine script-host tests, including the new batch isolation and failure checks, also passed.

The [logical fingerprint helper](../../2026-11-17/lifetime-compact-reads/tools/logicalfp.py) was applied to separate source copies with hook locations adapted to the current checker. All 31 pass, discovery and validation checkpoints matched on the eight examples. The current checker enters class analysis directly for eligible calls and no longer defines `LIFE_CONCRETE_FRAMES`. None of the samples reached 2,000 frames.

Run from the repository root on Linux with the unprofiled native binaries, Node and the two pinned wtime hosts. Set `D=bench/results/2026-12-11/compiler-front-end`. The scripts record input revision and binary hashes. Add `--examples-only` to the measure command with a separate output path for the native repeat.

```sh
export GOOSEW_DAEMON=0
python3 "$D/measure.py" --before "$BASELINE" --after "$CANDIDATE" --node "$NODE" \
  --wtime "$WTIME" --wtime-aot "$WTIME_AOT" --output build/results.json
"$CANDIDATE" selfhost/main.goose --stdlib stdlib --target wasm-direct \
  --wasm-memory64 --wasm-max-pages 65536 -O2 -o build/release.wasm
"$BASELINE" selfhost/main.goose --stdlib stdlib --wasm-memory64 \
  --wasm-region-stats --wasm-max-pages 65536 -O0 -o build/dev.wasm
for module in release dev; do
  python3 "$D/batch.py" --before "$BASELINE" --node "$NODE" \
    --module "build/$module.wasm" --output "build/batch-$module.json"
done
python3 "$D/batch.py" --before "$BASELINE" --node "$NODE" --include-debug \
  --module build/release.wasm --output build/batch-debug.json
python3 bench/everyday_charts.py
```
