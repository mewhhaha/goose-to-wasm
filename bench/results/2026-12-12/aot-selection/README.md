# When to start the native AOT worker

With explicit `--jobs 8`, the [optional compiler](../../../../selfhost/aot-jobs/README.md) built four small examples **18–24% faster by median paired elapsed time** after qualification finished. Both versions kept the worker for the compiler self-build. Its timing was inconclusive.

## Why size alone misses some cases

The driver copies 19 typed tables to a worker so it can emit code while the parent checks lifetimes. On small programs there is little time to recover the cost of the copy and the extra thread. Previously, setting an explicit job count bypassed the automatic threshold of 32,768 parsed nodes.

A generated program with 4,000 scalar functions exceeds that threshold. In a preliminary trace the worker launch and transfer took 3.2 ms and the remaining checks finished just 0.27 ms later. The driver now runs the existing pure-value lifetime check before launching a worker on eligible large programs. A successful check finishes lifetime analysis. If it declines, the complete analysis runs as before. Both explicit and automatic scheduling use the size threshold. The ordinary path can still parallelize the individual stages.

## Paired builds

The [repeat](repeat.json) ran after the test suites finished. Times are medians in milliseconds. Changes are medians of the percentage changes within pairs. Negative means less time or work. Wins count pairs in which the new driver finished sooner.

| Input | Previous ms | Current ms | Elapsed change | CPU change | Instructions | Wins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| sieve | 13.10 | 10.29 | -22.7% | -28.1% | -0.3% | 15/16 |
| sudoku | 13.19 | 10.40 | -23.0% | -23.5% | -0.3% | 15/16 |
| maze | 18.78 | 15.56 | -18.3% | -18.6% | -0.1% | 16/16 |
| vm | 14.06 | 10.63 | -23.7% | -25.4% | -0.2% | 16/16 |
| chain100 | 11.28 | 9.03 | -20.9% | -1.7% | -0.3% | 13/16 |
| chain1000 | 22.56 | 18.65 | -13.9% | -7.5% | -0.3% | 15/16 |
| chain4000 | 64.11 | 54.53 | -18.2% | -10.7% | -0.7% | 15/16 |
| selfhost | 1249.58 | 1221.87 | +1.2% | +0.2% | +0.0% | 4/8 |

In the [first run](loaded.json), qualification was running concurrently. The new driver won 63 of 64 example pairs and reduced paired elapsed time by 17–34%. The compiler self-build took 1.8% longer by paired median and won three of eight pairs. In the repeat it took 1.2% longer by paired median and won four of eight, even though its overall median fell. Both runs showed less than 0.02% difference in median instructions on the self-build. The measurements support avoiding unnecessary launches on the smaller workloads. They do not establish an improvement on the compiler itself.

[The harness](measure.py) alternates order and retains all trials. Both drivers run in fresh processes with eight jobs and full optimization. They have no profile, daemon or compiler output cache. Both use the same library. The examples and generated programs use Wasm32 as the intermediate form. The self-build uses Wasm64. We include process startup and output writes, then check every executable digest outside the timer. The previous driver used the worker for all inputs. The updated driver used it only for the self-build. Results are specific to these programs and host.

## Qualification

The [standard compiler checks](qualification.json) reached a fixed point, matched all 10,721 equivalence rows and passed 54 native checks. Default and Memory64 conformance had only the two and six expected gaps respectively. The default suite finished using the unchanged fixtures at `2d16f91` to reuse GCC builds keyed by source path. We stopped the duplicate run. One unit test initially failed with a stale local host that lacked `--memory-limit-mib`. With the [pinned host](../wtime-refresh/hosts.json), the 17 host tests, nine threading tests and CLI runner check passed. The optional driver has separate differential checks described below.

## Reproduce

Use the [unprofiled bootstrap compiler](../aot-overlap/README.md#reproduce) from `2d16f91` for both builds. Set `GW` to its absolute path. We used Clang 23.1.5, Rust 1.99.1, Linux x86-64 on a Ryzen 7 7800X3D, and the same in-process wtime library at `2dc65a8183da132842d2317e9bb56d0d79fca216`. Linux user instruction counters must be available. Run from the repository root.

```bash
export GOOSEW_DAEMON=0 RUSTUP_TOOLCHAIN=1.99.1
X="$(mktemp -d)"
mkdir "$X/previous" "$X/frozen"
git archive 31905d82208950530f31beb26d6fe6b451b45524 'selfhost/*.goose' selfhost/aot-jobs native stdlib host/wtime-aot-ffi |
  tar xf - -C "$X/previous"
git archive aeb051c4d6aace8fea3663910425b069433c6cba 'selfhost/*.goose' native stdlib |
  tar xf - -C "$X/frozen"
python3 -B "$X/previous/selfhost/aot-jobs/build.py" --compiler "$GW" -o "$X/before"
python3 -B selfhost/aot-jobs/build.py --compiler "$GW" -o "$X/after"
python3 -B bench/results/2026-12-12/aot-selection/measure.py \
  "$X/before/goosew-aot-jobs" "$X/after/goosew-aot-jobs" \
  "$X/after/libgoose_wtime_aot.so" "$X/frozen" "$X/results.json"
```

The [differential checks](checks.json) also use the [standard compiler and library](../../../../selfhost/aot-jobs/README.md#verify-the-build). They cover both scheduling choices, guard conditions, fallback, diagnostics and output collisions. The generated programs printed 4950 and 7998000. The emitted x64 compiler reproduced the 9,892,635-byte reference Wasm64 module exactly.
