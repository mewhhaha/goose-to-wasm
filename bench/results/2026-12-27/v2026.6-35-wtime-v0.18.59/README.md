# Building goosew with `goosew v2026.6-35` and `wtime-aot v0.18.59`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/52097288028) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V45 | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 | EPYC 7763 | EPYC 9V74 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 254 ms (1,106×) | 280 ms (1,253×) | 290 ms (1,220×) | 311 ms (1,630×) | 316 ms (1,594×) | 318 ms (1,531×) |
| Direct Wasm64, `--jobs 1` | 475 ms (592×) | 527 ms (667×) | 548 ms (644×) | 578 ms (877×) | 582 ms (864×) | 611 ms (797×) |
| Direct Wasm64, `--jobs 2` | 292 ms (964×) | 330 ms (1,066×) | 345 ms (1,025×) | 353 ms (1,434×) | 354 ms (1,420×) | 364 ms (1,338×) |
| Direct Wasm64, `--jobs 3` | 253 ms (1,113×) | 288 ms (1,222×) | 294 ms (1,204×) | 317 ms (1,597×) | 318 ms (1,582×) | 318 ms (1,531×) |
| Direct Wasm64, `--jobs 4` | 257 ms (1,096×) | 285 ms (1,234×) | 290 ms (1,220×) | 313 ms (1,621×) | 314 ms (1,600×) | 315 ms (1,548×) |
| `goosew` + `wtime-aot` | 524 ms (537×) | 600 ms (585×) | 606 ms (583×) | 810 ms (626×) | 807 ms (623×) | 763 ms (639×) |
| `goosew` + Clang | 25.2 s (11×) | 28.5 s (12×) | 28.4 s (12×) | 49.6 s (10×) | 49.2 s (10×) | 43.6 s (11×) |
| Upstream Goose + Clang | 281.3 s | 351.4 s | 353.3 s | 506.7 s | 502.9 s | 487.2 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V45 | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 | EPYC 7763 | EPYC 9V74 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 389 | 472 | 481 | 471 | 479 | 492 |
| `v2026.6-18`, `--jobs 4` | 258 | 299 | 300 | 303 | 307 | 309 |
| `v2026.6-32`, `--jobs 1` | 440 | 543 | 563 | 580 | 586 | 607 |
| `v2026.6-32`, `--jobs 4` | 239 | 287 | 287 | 311 | 317 | 313 |
| `v2026.6-33`, `--jobs 1` | 466 | 548 | 562 | 578 | 584 | 600 |
| `v2026.6-33`, `--jobs 4` | 241 | 287 | 291 | 311 | 314 | 315 |
| `v2026.6-34`, `--jobs 1` | 449 | 541 | 556 | 578 | 585 | 600 |
| `v2026.6-34`, `--jobs 4` | 244 | 287 | 289 | 311 | 315 | 313 |
| `v2026.6-35`, `--jobs 1` | 453 | 547 | 558 | 578 | 585 | 604 |
| `v2026.6-35`, `--jobs 4` | 239 | 286 | 289 | 311 | 313 | 314 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V45 | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 | EPYC 7763 | EPYC 9V74 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 443 | 554 | 558 | 578 | 585 | 611 |
| 2 | 460 | 551 | 577 | 596 | 600 | 623 |
| 3 | 600 | 729 | 759 | 799 | 807 | 831 |
| 4 | 671 | 815 | 837 | 915 | 918 | 912 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.2 | 8.0 | 114.9 | 89.2 | 589 |
| sieve | 5.5 | 12.3 | 160.6 | 134.1 | 5,093 |
| sudoku | 5.7 | 12.5 | 193.7 | 137.3 | 5,201 |
| vm | 5.5 | 12.6 | 234.7 | 147.5 | 11,037 |
| life | 5.8 | 14.6 | 356.9 | 191.5 | 8,647 |
| tour | 6.1 | 15.7 | 293.5 | 152.5 | 15,889 |
| maze | 6.4 | 14.6 | 315.2 | 201.6 | 10,013 |
| sorting | 9.7 | 21.0 | 507.4 | 354.0 | 26,259 |

## What was measured

- `goose-to-wasm-v2026.6-35-linux-x64.tar.gz`, SHA-256 `3031d5fd6b13976c18bf4c27ea1fca973a9f5c173fd15617305a548939081695`
- `wtime-aot-v0.18.59-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `c3d6761af1bf893e35b3472561c90de052fa955bb7d544d31615cef5c7e2bdec`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-32-linux-x64.tar.gz`, SHA-256 `feccf2966264d485a01edcac1c527f298c23b4b5db79a38368a431308ef24279`
- `goose-to-wasm-v2026.6-33-linux-x64.tar.gz`, SHA-256 `8bcda537278794b9d133512889b7272eed0ae649f2f3053108d88e77cc606919`
- `goose-to-wasm-v2026.6-34-linux-x64.tar.gz`, SHA-256 `9abc61139cf2efe3eeb2a1800fade9225e68623037ec4792c837dda31b7f15a9`
