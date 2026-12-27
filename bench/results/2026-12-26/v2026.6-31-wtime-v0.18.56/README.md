# Building goosew with `goosew v2026.6-31` and `wtime-aot v0.18.56`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51952525383) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V45 | EPYC 9V45 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 229 ms (1,217×) | 230 ms (1,322×) | 261 ms (1,461×) | 283 ms (1,249×) | 315 ms (1,606×) | 345 ms (1,218×) |
| Direct Wasm64, `--jobs 1` | 429 ms (648×) | 424 ms (716×) | 505 ms (756×) | 539 ms (656×) | 581 ms (869×) | 643 ms (653×) |
| Direct Wasm64, `--jobs 2` | 263 ms (1,060×) | 261 ms (1,160×) | 302 ms (1,264×) | 338 ms (1,045×) | 355 ms (1,424×) | 396 ms (1,060×) |
| Direct Wasm64, `--jobs 3` | 228 ms (1,223×) | 223 ms (1,360×) | 266 ms (1,433×) | 288 ms (1,226×) | 319 ms (1,584×) | 353 ms (1,191×) |
| Direct Wasm64, `--jobs 4` | 227 ms (1,224×) | 229 ms (1,325×) | 263 ms (1,455×) | 284 ms (1,243×) | 312 ms (1,619×) | 343 ms (1,226×) |
| `goosew` + `wtime-aot` | 471 ms (591×) | 471 ms (644×) | 600 ms (637×) | 585 ms (604×) | 794 ms (637×) | 772 ms (545×) |
| `goosew` + Clang | 24.1 s (12×) | 26.3 s (12×) | 33.6 s (11×) | 28.6 s (12×) | 49.8 s (10×) | 37.6 s (11×) |
| Upstream Goose + Clang | 278.4 s | 303.4 s | 381.9 s | 353.3 s | 505.3 s | 420.1 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V45 | EPYC 9V45 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 387 | 357 | 434 | 451 | 484 | 548 |
| `v2026.6-18`, `--jobs 4` | 250 | 235 | 271 | 291 | 307 | 344 |
| `v2026.6-28`, `--jobs 1` | 510 | 476 | 586 | 605 | 665 | 737 |
| `v2026.6-28`, `--jobs 4` | 301 | 288 | 343 | 335 | 386 | 415 |
| `v2026.6-29`, `--jobs 1` | 513 | 479 | 580 | 590 | 663 | 744 |
| `v2026.6-29`, `--jobs 4` | 297 | 283 | 340 | 337 | 386 | 419 |
| `v2026.6-30`, `--jobs 1` | 440 | 425 | 501 | 527 | 579 | 640 |
| `v2026.6-30`, `--jobs 4` | 243 | 242 | 274 | 288 | 331 | 363 |
| `v2026.6-31`, `--jobs 1` | 441 | 425 | 504 | 521 | 581 | 648 |
| `v2026.6-31`, `--jobs 4` | 234 | 227 | 262 | 277 | 313 | 351 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V45 | EPYC 9V45 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 435 | 424 | 520 | 515 | 586 | 637 |
| 2 | 452 | 440 | 535 | 551 | 599 | 649 |
| 3 | 600 | 594 | 699 | 740 | 803 | 871 |
| 4 | 735 | 746 | 793 | 810 | 914 | 1,041 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.2 | 7.3 | 102.9 | 84.2 | 589 |
| sieve | 5.5 | 11.1 | 141.9 | 122.2 | 5,096 |
| sudoku | 5.5 | 11.2 | 168.7 | 124.0 | 5,245 |
| vm | 5.4 | 11.2 | 205.6 | 133.4 | 11,037 |
| life | 5.7 | 12.4 | 311.5 | 168.5 | 8,914 |
| tour | 5.9 | 13.5 | 256.0 | 135.6 | 15,995 |
| maze | 6.6 | 13.0 | 276.9 | 177.4 | 10,190 |
| sorting | 9.0 | 18.1 | 441.3 | 310.3 | 26,268 |

## What was measured

- `goose-to-wasm-v2026.6-31-linux-x64.tar.gz`, SHA-256 `c47fd8016d42e4443798e53033db76393629d2f49b11899dc2b4075ab6f96e17`
- `wtime-aot-v0.18.56-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `c859f548c44c5597ca5cce839c87a811aeb639e76ea74900c6561b64c49efe37`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-28-linux-x64.tar.gz`, SHA-256 `68024f74a7921f8f3af648fbb7e3f39691cf922ad0037cd2d35cf22fc7e6a0a9`
- `goose-to-wasm-v2026.6-29-linux-x64.tar.gz`, SHA-256 `1adcbdf884ec828d938e394fb051c3f5f0171d0bba7e9cbc670ce5e50e7bce69`
- `goose-to-wasm-v2026.6-30-linux-x64.tar.gz`, SHA-256 `f5a73b41841a94d98ea6488df68bee99661161b0c90c8a42d30d57eb0352a8b7`
