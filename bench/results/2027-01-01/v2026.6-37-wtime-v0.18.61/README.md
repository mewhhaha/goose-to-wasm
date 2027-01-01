# Building goosew with `goosew v2026.6-37` and `wtime-aot v0.18.61`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/53086217436) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 8573C | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 264 ms (1,298×) | 270 ms (1,294×) | 282 ms (1,228×) | 289 ms (1,217×) | 302 ms (1,221×) | 317 ms (1,586×) |
| Direct Wasm64, `--jobs 1` | 476 ms (719×) | 487 ms (718×) | 532 ms (652×) | 550 ms (640×) | 536 ms (688×) | 589 ms (853×) |
| Direct Wasm64, `--jobs 2` | 311 ms (1,100×) | 321 ms (1,091×) | 331 ms (1,047×) | 341 ms (1,033×) | 349 ms (1,059×) | 358 ms (1,404×) |
| Direct Wasm64, `--jobs 3` | 272 ms (1,260×) | 279 ms (1,254×) | 287 ms (1,207×) | 292 ms (1,207×) | 311 ms (1,188×) | 322 ms (1,564×) |
| Direct Wasm64, `--jobs 4` | 267 ms (1,284×) | 269 ms (1,298×) | 282 ms (1,229×) | 287 ms (1,224×) | 301 ms (1,228×) | 316 ms (1,590×) |
| `goosew` + `wtime-aot` | 590 ms (581×) | 596 ms (587×) | 609 ms (570×) | 614 ms (573×) | 702 ms (526×) | 824 ms (611×) |
| `goosew` + Clang | 27.7 s (12×) | 28.5 s (12×) | 28.3 s (12×) | 29.7 s (12×) | 32.8 s (11×) | 49.6 s (10×) |
| Upstream Goose + Clang | 342.6 s | 349.8 s | 346.8 s | 351.8 s | 369.3 s | 503.0 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 8573C | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 372 | 407 | 428 | 494 | 437 | 480 |
| `v2026.6-18`, `--jobs 4` | 257 | 268 | 285 | 309 | 291 | 314 |
| `v2026.6-34`, `--jobs 1` | 458 | 487 | 512 | 567 | 530 | 585 |
| `v2026.6-34`, `--jobs 4` | 260 | 274 | 279 | 293 | 303 | 318 |
| `v2026.6-35`, `--jobs 1` | 458 | 482 | 518 | 564 | 530 | 584 |
| `v2026.6-35`, `--jobs 4` | 260 | 273 | 279 | 294 | 301 | 316 |
| `v2026.6-36`, `--jobs 1` | 457 | 490 | 516 | 567 | 530 | 588 |
| `v2026.6-36`, `--jobs 4` | 263 | 272 | 280 | 296 | 301 | 316 |
| `v2026.6-37`, `--jobs 1` | 461 | 488 | 517 | 569 | 530 | 585 |
| `v2026.6-37`, `--jobs 4` | 261 | 270 | 279 | 295 | 302 | 315 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 6975P-C | Xeon 8573C | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 457 | 516 | 519 | 558 | 543 | 584 |
| 2 | 495 | 559 | 544 | 577 | 570 | 607 |
| 3 | 675 | 726 | 730 | 756 | 779 | 813 |
| 4 | 772 | 802 | 798 | 834 | 916 | 920 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 2.9 | 7.8 | 94.1 | 76.3 | 589 |
| sieve | 5.0 | 11.8 | 132.1 | 113.8 | 5,093 |
| sudoku | 5.0 | 11.9 | 159.4 | 114.9 | 5,201 |
| vm | 5.0 | 11.6 | 194.3 | 123.4 | 11,037 |
| life | 5.2 | 13.5 | 296.6 | 158.9 | 8,647 |
| tour | 5.4 | 14.6 | 242.1 | 127.4 | 15,889 |
| maze | 5.8 | 13.3 | 262.4 | 168.5 | 10,013 |
| sorting | 8.7 | 19.4 | 404.7 | 295.5 | 26,259 |

## What was measured

- `goose-to-wasm-v2026.6-37-linux-x64.tar.gz`, SHA-256 `20c57ea9def5ac68da7521bdf53628f5366e8768d2f73b4cd551da5e12e79f41`
- `wtime-aot-v0.18.61-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `c4983f7d27e3e46e32c82a49d00dee771cc86b3a91c55205e881f4ebd6b85ae9`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-34-linux-x64.tar.gz`, SHA-256 `9abc61139cf2efe3eeb2a1800fade9225e68623037ec4792c837dda31b7f15a9`
- `goose-to-wasm-v2026.6-35-linux-x64.tar.gz`, SHA-256 `3031d5fd6b13976c18bf4c27ea1fca973a9f5c173fd15617305a548939081695`
- `goose-to-wasm-v2026.6-36-linux-x64.tar.gz`, SHA-256 `7403a44f0db40691173e7d945a12ac78a9dacb7b3060af8ee2fb0f126f00de6d`
