# Building goosew with `goosew v2026.6-29` and `wtime-aot v0.18.55`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51813253478) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V45 | Xeon 6975P-C | EPYC 7763 | EPYC 7763 | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 308 ms (878×) | 334 ms (1,062×) | 381 ms (1,309×) | 392 ms (1,278×) | 400 ms (1,265×) | 454 ms (983×) |
| Direct Wasm64, `--jobs 1` | 507 ms (532×) | 588 ms (603×) | 650 ms (768×) | 662 ms (757×) | 670 ms (756×) | 799 ms (558×) |
| Direct Wasm64, `--jobs 2` | 310 ms (871×) | 363 ms (976×) | 399 ms (1,251×) | 406 ms (1,233×) | 408 ms (1,242×) | 487 ms (916×) |
| Direct Wasm64, `--jobs 3` | 307 ms (879×) | 336 ms (1,056×) | 379 ms (1,315×) | 391 ms (1,282×) | 393 ms (1,289×) | 449 ms (993×) |
| Direct Wasm64, `--jobs 4` | 301 ms (898×) | 336 ms (1,057×) | 383 ms (1,305×) | 393 ms (1,276×) | 396 ms (1,278×) | 449 ms (993×) |
| `goosew` + `wtime-aot` | 515 ms (524×) | 618 ms (573×) | 829 ms (602×) | 839 ms (597×) | 843 ms (601×) | 874 ms (510×) |
| `goosew` + Clang | 29.5 s (9×) | 29.3 s (12×) | 49.8 s (10×) | 50.7 s (10×) | 50.8 s (10×) | 41.5 s (11×) |
| Upstream Goose + Clang | 269.9 s | 354.6 s | 499.0 s | 501.2 s | 506.6 s | 445.7 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.5 | 8.4 | 133.3 | 101.8 | 589 |
| sieve | 6.2 | 13.3 | 188.8 | 154.0 | 5,096 |
| sudoku | 6.2 | 13.3 | 226.3 | 156.2 | 5,245 |
| vm | 6.2 | 13.5 | 280.4 | 169.2 | 11,385 |
| life | 6.5 | 14.9 | 421.3 | 220.8 | 8,914 |
| tour | 6.7 | 16.3 | 347.8 | 175.1 | 15,995 |
| maze | 7.5 | 15.8 | 374.1 | 232.2 | 10,190 |
| sorting | 11.0 | 22.6 | 647.4 | 413.3 | 26,371 |

## What was measured

- `goose-to-wasm-v2026.6-29-linux-x64.tar.gz`, SHA-256 `1adcbdf884ec828d938e394fb051c3f5f0171d0bba7e9cbc670ce5e50e7bce69`
- `wtime-aot-v0.18.55-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `b5923846735f2866b38fe68813a3d6961e8da2bf81fc02adabf26398e0fc64b3`
