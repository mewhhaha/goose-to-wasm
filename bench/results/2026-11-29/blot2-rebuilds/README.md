# Blot2 rebuilds with warning diagnostics

Four range warnings previously prevented this 79.0k-line program from using the whole-build cache. The compiler now records the rendered warnings alongside the dependency manifest. A validated hit replays stderr and restores the artifact. Diagnostic format and effective color mode participate in the key.

| Unchanged Wasm64 build | Median wall time |
|---|---:|
| Snapshot 78 sources, Clang -O2, unprofiled | 1,582 ms |
| Same build with warning replay | 121 ms |

Five paired runs alternated compiler order. The machine was also doing qualification work (1-minute load 40–51 on 16 logical CPUs). Each pair produced identical Wasm, diagnostics and Fibonacci output. Priming the cache took 5.11 s and 6.48 s respectively. The new compiler writes the whole artifact on the first warning-bearing build. These measurements do not establish an improvement for changed inputs. [Paired results](warnings.json)

![Five paired unchanged builds](warnings.svg)

## Released v2026.4-9 reference

| Wasm64 build | Compile | Compile and build Fibonacci on x64 |
|---|---:|---:|
| Cold -O0 | 2.05 s | |
| Cold -O2 | 2.06 s | |
| Unchanged, primed cache | 669 ms | |
| Scalar edit, -O0 | 655 ms | 904 ms |
| Structural edit, -O0 | 811 ms | 1,065 ms |

These are five-run medians from the released PGO executable on a shared machine (1-minute load approximately 14). The engine compiles the edited module with its incremental cache, then runs Blot2 to build Fibonacci. The table measures that entire operation. The JSON pins the compiler, engine, input tree and library by SHA-256 and records each wall time. [Release measurements](release.json)

## Reproduction

Use the frozen snapshot-78 Blot2 input and the standard library from commit 190ba2e. Run the benchmark on a private copy through the included harness.

```sh
python3 bench/results/2026-11-29/blot2-rebuilds/measure.py \
  /path/to/baseline /path/to/candidate --blot /path/to/frozen/blot2 \
  --stdlib /path/to/snapshot-78/stdlib --rounds 5 --output results.json
```

For the release reference, supply only the release compiler. The harness uses eight compiler workers and the release engine at build/bin/goose-wtime-aot.

The warning-replay build reached a bootstrap fixed point. All 10,061 equivalence comparisons matched the released compiler. The default and memory64 conformance suites had zero unexpected failures, and the native checks and unit tests passed. [Qualification summary](qualification-warnings.json)
