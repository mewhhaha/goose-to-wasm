# Building goosew with `goosew v2026.6-30` and `wtime-aot v0.18.56`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51922468236) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V74 | EPYC 9V74 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 266 ms (1,418×) | 268 ms (1,412×) | 269 ms (1,467×) | 280 ms (1,240×) | 329 ms (1,521×) | 330 ms (1,527×) |
| Direct Wasm64, `--jobs 1` | 485 ms (780×) | 481 ms (786×) | 486 ms (813×) | 483 ms (720×) | 576 ms (870×) | 578 ms (872×) |
| Direct Wasm64, `--jobs 2` | 304 ms (1,245×) | 302 ms (1,254×) | 303 ms (1,301×) | 326 ms (1,067×) | 364 ms (1,375×) | 367 ms (1,373×) |
| Direct Wasm64, `--jobs 3` | 269 ms (1,403×) | 267 ms (1,419×) | 268 ms (1,473×) | 286 ms (1,214×) | 331 ms (1,515×) | 333 ms (1,514×) |
| Direct Wasm64, `--jobs 4` | 269 ms (1,406×) | 268 ms (1,414×) | 269 ms (1,468×) | 280 ms (1,241×) | 329 ms (1,525×) | 332 ms (1,520×) |
| `goosew` + `wtime-aot` | 607 ms (623×) | 606 ms (624×) | 606 ms (651×) | 587 ms (593×) | 804 ms (623×) | 807 ms (625×) |
| `goosew` + Clang | 33.1 s (11×) | 32.9 s (11×) | 34.1 s (12×) | 28.0 s (12×) | 48.8 s (10×) | 50.4 s (10×) |
| Upstream Goose + Clang | 378.0 s | 378.5 s | 394.9 s | 347.6 s | 500.9 s | 504.4 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V74 | EPYC 9V74 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 407 | 401 | 409 | 410 | 479 | 473 |
| `v2026.6-18`, `--jobs 4` | 261 | 256 | 262 | 270 | 308 | 309 |
| `v2026.6-27`, `--jobs 1` | 537 | 529 | 542 | 537 | 636 | 632 |
| `v2026.6-27`, `--jobs 4` | 296 | 291 | 295 | 307 | 360 | 357 |
| `v2026.6-28`, `--jobs 1` | 554 | 547 | 560 | 566 | 660 | 653 |
| `v2026.6-28`, `--jobs 4` | 322 | 316 | 323 | 319 | 388 | 384 |
| `v2026.6-29`, `--jobs 1` | 558 | 548 | 563 | 562 | 655 | 649 |
| `v2026.6-29`, `--jobs 4` | 322 | 319 | 322 | 317 | 386 | 383 |
| `v2026.6-30`, `--jobs 1` | 484 | 479 | 487 | 480 | 576 | 574 |
| `v2026.6-30`, `--jobs 4` | 269 | 267 | 270 | 279 | 330 | 327 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V74 | EPYC 9V74 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 487 | 499 | 510 | 487 | 579 | 569 |
| 2 | 507 | 535 | 539 | 528 | 594 | 588 |
| 3 | 665 | 656 | 668 | 712 | 797 | 802 |
| 4 | 796 | 784 | 796 | 796 | 903 | 902 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.3 | 7.2 | 110.6 | 88.0 | 589 |
| sieve | 5.4 | 11.2 | 153.1 | 129.6 | 5,096 |
| sudoku | 5.5 | 11.3 | 181.4 | 130.4 | 5,245 |
| vm | 5.4 | 11.5 | 219.4 | 140.3 | 11,385 |
| life | 5.7 | 12.8 | 326.0 | 178.7 | 8,914 |
| tour | 6.0 | 14.0 | 270.4 | 143.4 | 15,995 |
| maze | 6.6 | 13.5 | 290.6 | 187.8 | 10,190 |
| sorting | 9.4 | 18.8 | 480.3 | 326.0 | 26,268 |

## What was measured

- `goose-to-wasm-v2026.6-30-linux-x64.tar.gz`, SHA-256 `f5a73b41841a94d98ea6488df68bee99661161b0c90c8a42d30d57eb0352a8b7`
- `wtime-aot-v0.18.56-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `c859f548c44c5597ca5cce839c87a811aeb639e76ea74900c6561b64c49efe37`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-27-linux-x64.tar.gz`, SHA-256 `12d86008caa5f8c1c936a0f1a5feab4066ccffeb419be3ceca2b97ef97dad640`
- `goose-to-wasm-v2026.6-28-linux-x64.tar.gz`, SHA-256 `68024f74a7921f8f3af648fbb7e3f39691cf922ad0037cd2d35cf22fc7e6a0a9`
- `goose-to-wasm-v2026.6-29-linux-x64.tar.gz`, SHA-256 `1adcbdf884ec828d938e394fb051c3f5f0171d0bba7e9cbc670ce5e50e7bce69`
