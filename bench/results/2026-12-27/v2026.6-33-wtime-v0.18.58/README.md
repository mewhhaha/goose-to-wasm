# Building goosew with `goosew v2026.6-33` and `wtime-aot v0.18.58`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/52033721057) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V74 | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 256 ms (1,469×) | 275 ms (1,255×) | 276 ms (1,280×) | 278 ms (1,270×) | 287 ms (1,220×) | 367 ms (1,203×) |
| Direct Wasm64, `--jobs 1` | 491 ms (768×) | 502 ms (688×) | 508 ms (695×) | 508 ms (694×) | 549 ms (638×) | 675 ms (654×) |
| Direct Wasm64, `--jobs 2` | 296 ms (1,271×) | 325 ms (1,064×) | 322 ms (1,097×) | 327 ms (1,079×) | 339 ms (1,032×) | 422 ms (1,045×) |
| Direct Wasm64, `--jobs 3` | 260 ms (1,448×) | 281 ms (1,231×) | 282 ms (1,252×) | 282 ms (1,252×) | 293 ms (1,197×) | 370 ms (1,194×) |
| Direct Wasm64, `--jobs 4` | 258 ms (1,458×) | 273 ms (1,264×) | 277 ms (1,276×) | 277 ms (1,275×) | 286 ms (1,226×) | 365 ms (1,208×) |
| `goosew` + `wtime-aot` | 608 ms (620×) | 593 ms (583×) | 597 ms (592×) | 593 ms (594×) | 604 ms (580×) | 821 ms (538×) |
| `goosew` + Clang | 33.1 s (11×) | 27.8 s (12×) | 29.4 s (12×) | 28.5 s (12×) | 28.6 s (12×) | 39.6 s (11×) |
| Upstream Goose + Clang | 376.6 s | 345.6 s | 353.4 s | 352.5 s | 350.3 s | 441.3 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V74 | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 409 | 421 | 432 | 402 | 443 | 579 |
| `v2026.6-18`, `--jobs 4` | 262 | 276 | 284 | 274 | 288 | 360 |
| `v2026.6-30`, `--jobs 1` | 485 | 497 | 503 | 483 | 508 | 678 |
| `v2026.6-30`, `--jobs 4` | 268 | 283 | 284 | 281 | 291 | 382 |
| `v2026.6-31`, `--jobs 1` | 487 | 490 | 508 | 488 | 518 | 682 |
| `v2026.6-31`, `--jobs 4` | 255 | 271 | 276 | 270 | 280 | 363 |
| `v2026.6-32`, `--jobs 1` | 493 | 502 | 515 | 495 | 532 | 685 |
| `v2026.6-32`, `--jobs 4` | 255 | 271 | 276 | 269 | 286 | 366 |
| `v2026.6-33`, `--jobs 1` | 489 | 498 | 517 | 490 | 534 | 688 |
| `v2026.6-33`, `--jobs 4` | 257 | 274 | 278 | 275 | 282 | 368 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V74 | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 503 | 510 | 513 | 476 | 530 | 689 |
| 2 | 510 | 537 | 550 | 522 | 541 | 692 |
| 3 | 670 | 722 | 726 | 733 | 725 | 927 |
| 4 | 796 | 803 | 812 | 821 | 802 | 1,106 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.0 | 7.3 | 93.2 | 75.0 | 589 |
| sieve | 5.0 | 11.1 | 131.7 | 111.7 | 5,093 |
| sudoku | 5.0 | 11.1 | 158.5 | 113.4 | 5,201 |
| vm | 5.0 | 11.4 | 193.0 | 122.2 | 11,037 |
| life | 5.2 | 13.0 | 294.6 | 158.1 | 8,647 |
| tour | 5.4 | 13.9 | 239.6 | 125.7 | 15,889 |
| maze | 6.0 | 13.2 | 261.0 | 166.2 | 10,013 |
| sorting | 8.7 | 19.0 | 404.0 | 293.4 | 26,259 |

## What was measured

- `goose-to-wasm-v2026.6-33-linux-x64.tar.gz`, SHA-256 `8bcda537278794b9d133512889b7272eed0ae649f2f3053108d88e77cc606919`
- `wtime-aot-v0.18.58-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `71a7e16b3b56f48be626870247d0a4ecaf9cfe71d38976313beba6fc23e976ac`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-30-linux-x64.tar.gz`, SHA-256 `f5a73b41841a94d98ea6488df68bee99661161b0c90c8a42d30d57eb0352a8b7`
- `goose-to-wasm-v2026.6-31-linux-x64.tar.gz`, SHA-256 `c47fd8016d42e4443798e53033db76393629d2f49b11899dc2b4075ab6f96e17`
- `goose-to-wasm-v2026.6-32-linux-x64.tar.gz`, SHA-256 `feccf2966264d485a01edcac1c527f298c23b4b5db79a38368a431308ef24279`
