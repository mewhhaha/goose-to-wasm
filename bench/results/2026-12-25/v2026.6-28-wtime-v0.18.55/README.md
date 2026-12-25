# Building goosew with `goosew v2026.6-28` and `wtime-aot v0.18.55`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51808554824) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 321 ms (1,087×) | 322 ms (1,093×) | 341 ms (1,048×) | 344 ms (1,036×) | 380 ms (1,311×) | 428 ms (1,029×) |
| Direct Wasm64, `--jobs 1` | 551 ms (633×) | 552 ms (637×) | 609 ms (586×) | 609 ms (586×) | 650 ms (767×) | 760 ms (579×) |
| Direct Wasm64, `--jobs 2` | 348 ms (1,004×) | 351 ms (1,001×) | 374 ms (955×) | 374 ms (953×) | 399 ms (1,251×) | 466 ms (945×) |
| Direct Wasm64, `--jobs 3` | 322 ms (1,083×) | 316 ms (1,114×) | 342 ms (1,043×) | 344 ms (1,038×) | 380 ms (1,313×) | 425 ms (1,037×) |
| Direct Wasm64, `--jobs 4` | 309 ms (1,129×) | 315 ms (1,118×) | 341 ms (1,047×) | 344 ms (1,037×) | 380 ms (1,313×) | 429 ms (1,026×) |
| `goosew` + `wtime-aot` | 607 ms (575×) | 610 ms (576×) | 627 ms (569×) | 627 ms (569×) | 824 ms (605×) | 854 ms (516×) |
| `goosew` + Clang | 29.7 s (12×) | 29.1 s (12×) | 29.9 s (12×) | 29.5 s (12×) | 49.1 s (10×) | 40.6 s (11×) |
| Upstream Goose + Clang | 348.9 s | 351.6 s | 356.8 s | 356.8 s | 498.6 s | 440.6 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 2.9 | 7.1 | 95.0 | 77.4 | 589 |
| sieve | 5.0 | 10.7 | 133.9 | 114.4 | 5,096 |
| sudoku | 5.0 | 10.7 | 160.4 | 117.2 | 5,245 |
| vm | 5.1 | 10.9 | 195.5 | 124.6 | 11,385 |
| life | 5.2 | 12.0 | 297.4 | 160.4 | 8,914 |
| tour | 5.4 | 13.0 | 244.0 | 128.7 | 15,995 |
| maze | 6.1 | 12.6 | 265.8 | 169.7 | 10,190 |
| sorting | 8.9 | 17.9 | 422.3 | 298.3 | 26,371 |

## What was measured

- `goose-to-wasm-v2026.6-28-linux-x64.tar.gz`, SHA-256 `68024f74a7921f8f3af648fbb7e3f39691cf922ad0037cd2d35cf22fc7e6a0a9`
- `wtime-aot-v0.18.55-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `b5923846735f2866b38fe68813a3d6961e8da2bf81fc02adabf26398e0fc64b3`
