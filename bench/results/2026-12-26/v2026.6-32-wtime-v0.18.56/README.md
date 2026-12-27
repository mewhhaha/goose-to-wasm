# Building goosew with `goosew v2026.6-32` and `wtime-aot v0.18.56`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51992830384) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V74 | EPYC 7763 | EPYC 7763 | EPYC 7763 | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 258 ms (1,473×) | 314 ms (1,614×) | 317 ms (1,574×) | 317 ms (1,585×) | 322 ms (1,702×) | 358 ms (1,205×) |
| Direct Wasm64, `--jobs 1` | 502 ms (755×) | 593 ms (853×) | 593 ms (842×) | 581 ms (865×) | 608 ms (902×) | 659 ms (655×) |
| Direct Wasm64, `--jobs 2` | 300 ms (1,263×) | 359 ms (1,411×) | 359 ms (1,391×) | 357 ms (1,408×) | 370 ms (1,485×) | 412 ms (1,049×) |
| Direct Wasm64, `--jobs 3` | 261 ms (1,453×) | 322 ms (1,571×) | 322 ms (1,551×) | 320 ms (1,571×) | 332 ms (1,652×) | 363 ms (1,188×) |
| Direct Wasm64, `--jobs 4` | 260 ms (1,458×) | 316 ms (1,603×) | 316 ms (1,579×) | 312 ms (1,610×) | 325 ms (1,689×) | 360 ms (1,198×) |
| `goosew` + `wtime-aot` | 596 ms (636×) | 794 ms (637×) | 799 ms (624×) | 788 ms (638×) | 809 ms (678×) | 788 ms (548×) |
| `goosew` + Clang | 33.5 s (11×) | 49.6 s (10×) | 49.0 s (10×) | 49.7 s (10×) | 54.9 s (10×) | 39.8 s (11×) |
| Upstream Goose + Clang | 379.2 s | 506.1 s | 499.0 s | 502.6 s | 548.8 s | 431.6 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V74 | EPYC 7763 | EPYC 7763 | EPYC 7763 | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 421 | 485 | 492 | 472 | 511 | 566 |
| `v2026.6-18`, `--jobs 4` | 275 | 308 | 308 | 308 | 326 | 357 |
| `v2026.6-29`, `--jobs 1` | 573 | 662 | 677 | 648 | 699 | 764 |
| `v2026.6-29`, `--jobs 4` | 330 | 398 | 393 | 381 | 409 | 428 |
| `v2026.6-30`, `--jobs 1` | 495 | 578 | 585 | 570 | 602 | 663 |
| `v2026.6-30`, `--jobs 4` | 272 | 330 | 330 | 327 | 349 | 371 |
| `v2026.6-31`, `--jobs 1` | 497 | 582 | 586 | 573 | 613 | 671 |
| `v2026.6-31`, `--jobs 4` | 256 | 312 | 313 | 311 | 327 | 360 |
| `v2026.6-32`, `--jobs 1` | 500 | 589 | 592 | 580 | 611 | 678 |
| `v2026.6-32`, `--jobs 4` | 259 | 315 | 314 | 312 | 329 | 362 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V74 | EPYC 7763 | EPYC 7763 | EPYC 7763 | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 502 | 590 | 589 | 580 | 646 | 688 |
| 2 | 517 | 607 | 609 | 606 | 673 | 663 |
| 3 | 677 | 815 | 828 | 808 | 873 | 892 |
| 4 | 839 | 925 | 937 | 921 | 986 | 1,078 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.6 | 8.4 | 142.5 | 104.5 | 589 |
| sieve | 6.3 | 13.2 | 198.5 | 157.5 | 5,093 |
| sudoku | 6.3 | 13.2 | 237.8 | 159.9 | 5,201 |
| vm | 6.2 | 13.3 | 295.8 | 172.9 | 11,037 |
| life | 6.5 | 14.8 | 436.4 | 226.0 | 8,647 |
| tour | 6.8 | 16.3 | 365.6 | 180.1 | 15,889 |
| maze | 7.5 | 15.7 | 389.1 | 237.7 | 10,013 |
| sorting | 10.9 | 22.1 | 682.6 | 425.5 | 26,259 |

## What was measured

- `goose-to-wasm-v2026.6-32-linux-x64.tar.gz`, SHA-256 `feccf2966264d485a01edcac1c527f298c23b4b5db79a38368a431308ef24279`
- `wtime-aot-v0.18.56-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `c859f548c44c5597ca5cce839c87a811aeb639e76ea74900c6561b64c49efe37`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-29-linux-x64.tar.gz`, SHA-256 `1adcbdf884ec828d938e394fb051c3f5f0171d0bba7e9cbc670ce5e50e7bce69`
- `goose-to-wasm-v2026.6-30-linux-x64.tar.gz`, SHA-256 `f5a73b41841a94d98ea6488df68bee99661161b0c90c8a42d30d57eb0352a8b7`
- `goose-to-wasm-v2026.6-31-linux-x64.tar.gz`, SHA-256 `c47fd8016d42e4443798e53033db76393629d2f49b11899dc2b4075ab6f96e17`
