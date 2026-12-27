# Building goosew with `goosew v2026.6-34` and `wtime-aot v0.18.58`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/52059980747) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V74 | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 268 ms (1,490×) | 284 ms (1,236×) | 299 ms (1,182×) | 303 ms (1,152×) | 305 ms (1,153×) | 312 ms (1,604×) |
| Direct Wasm64, `--jobs 1` | 521 ms (767×) | 535 ms (657×) | 575 ms (615×) | 585 ms (597×) | 598 ms (588×) | 579 ms (864×) |
| Direct Wasm64, `--jobs 2` | 307 ms (1,302×) | 341 ms (1,031×) | 352 ms (1,005×) | 361 ms (966×) | 363 ms (969×) | 353 ms (1,418×) |
| Direct Wasm64, `--jobs 3` | 269 ms (1,486×) | 286 ms (1,230×) | 303 ms (1,166×) | 309 ms (1,129×) | 307 ms (1,144×) | 316 ms (1,583×) |
| Direct Wasm64, `--jobs 4` | 270 ms (1,481×) | 283 ms (1,240×) | 301 ms (1,176×) | 303 ms (1,152×) | 304 ms (1,156×) | 312 ms (1,604×) |
| `goosew` + `wtime-aot` | 621 ms (644×) | 598 ms (587×) | 620 ms (570×) | 627 ms (557×) | 616 ms (570×) | 806 ms (621×) |
| `goosew` + Clang | 34.6 s (12×) | 29.4 s (12×) | 29.3 s (12×) | 28.7 s (12×) | 28.4 s (12×) | 50.0 s (10×) |
| Upstream Goose + Clang | 399.9 s | 351.4 s | 353.5 s | 349.3 s | 351.7 s | 500.6 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V74 | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 441 | 457 | 500 | 523 | 514 | 473 |
| `v2026.6-18`, `--jobs 4` | 292 | 297 | 309 | 325 | 315 | 310 |
| `v2026.6-31`, `--jobs 1` | 511 | 539 | 570 | 585 | 581 | 574 |
| `v2026.6-31`, `--jobs 4` | 264 | 283 | 299 | 306 | 297 | 309 |
| `v2026.6-32`, `--jobs 1` | 517 | 546 | 572 | 596 | 595 | 580 |
| `v2026.6-32`, `--jobs 4` | 267 | 286 | 304 | 308 | 298 | 312 |
| `v2026.6-33`, `--jobs 1` | 517 | 537 | 578 | 592 | 584 | 580 |
| `v2026.6-33`, `--jobs 4` | 268 | 288 | 301 | 311 | 293 | 312 |
| `v2026.6-34`, `--jobs 1` | 517 | 538 | 578 | 589 | 586 | 578 |
| `v2026.6-34`, `--jobs 4` | 268 | 284 | 301 | 306 | 295 | 311 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V74 | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 540 | 519 | 570 | 591 | 590 | 578 |
| 2 | 541 | 564 | 586 | 599 | 593 | 596 |
| 3 | 710 | 753 | 764 | 780 | 775 | 799 |
| 4 | 805 | 823 | 836 | 860 | 846 | 910 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.0 | 7.4 | 94.7 | 77.8 | 589 |
| sieve | 5.0 | 11.2 | 133.5 | 114.5 | 5,093 |
| sudoku | 5.1 | 11.3 | 160.7 | 115.7 | 5,201 |
| vm | 5.1 | 11.6 | 195.0 | 124.4 | 11,037 |
| life | 5.3 | 13.1 | 298.4 | 160.6 | 8,647 |
| tour | 5.4 | 14.1 | 242.7 | 128.0 | 15,889 |
| maze | 5.8 | 13.1 | 265.0 | 168.9 | 10,013 |
| sorting | 8.9 | 18.8 | 407.2 | 296.0 | 26,259 |

## What was measured

- `goose-to-wasm-v2026.6-34-linux-x64.tar.gz`, SHA-256 `9abc61139cf2efe3eeb2a1800fade9225e68623037ec4792c837dda31b7f15a9`
- `wtime-aot-v0.18.58-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `71a7e16b3b56f48be626870247d0a4ecaf9cfe71d38976313beba6fc23e976ac`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-31-linux-x64.tar.gz`, SHA-256 `c47fd8016d42e4443798e53033db76393629d2f49b11899dc2b4075ab6f96e17`
- `goose-to-wasm-v2026.6-32-linux-x64.tar.gz`, SHA-256 `feccf2966264d485a01edcac1c527f298c23b4b5db79a38368a431308ef24279`
- `goose-to-wasm-v2026.6-33-linux-x64.tar.gz`, SHA-256 `8bcda537278794b9d133512889b7272eed0ae649f2f3053108d88e77cc606919`
