# Building goosew with `goosew v2026.6-40` and `wtime-aot v0.18.64`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/53253452375) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | Xeon 6973P-C | Xeon 6973P-C | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 173 ms (1,992×) | 180 ms (1,963×) | 183 ms (1,972×) | 183 ms (1,941×) | 269 ms (1,872×) | 270 ms (1,849×) |
| Direct Wasm64, `--jobs 1` | 319 ms (1,081×) | 334 ms (1,058×) | 339 ms (1,063×) | 340 ms (1,043×) | 458 ms (1,101×) | 463 ms (1,078×) |
| Direct Wasm64, `--jobs 2` | 201 ms (1,720×) | 210 ms (1,686×) | 209 ms (1,719×) | 210 ms (1,685×) | 282 ms (1,785×) | 285 ms (1,753×) |
| Direct Wasm64, `--jobs 3` | 186 ms (1,854×) | 196 ms (1,802×) | 195 ms (1,850×) | 196 ms (1,805×) | 280 ms (1,802×) | 282 ms (1,774×) |
| Direct Wasm64, `--jobs 4` | 173 ms (2,001×) | 181 ms (1,950×) | 182 ms (1,977×) | 183 ms (1,941×) | 269 ms (1,873×) | 272 ms (1,840×) |
| `goosew` + `wtime-aot` | 369 ms (936×) | 384 ms (921×) | 388 ms (928×) | 389 ms (911×) | 578 ms (871×) | 581 ms (860×) |
| `goosew` + Clang | 48.4 s (7×) | 52.5 s (7×) | 52.0 s (7×) | 48.9 s (7×) | 71.2 s (7×) | 71.8 s (7×) |
| Upstream Goose + Clang | 345.4 s | 353.8 s | 360.0 s | 354.3 s | 503.8 s | 499.5 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | Xeon 6973P-C | Xeon 6973P-C | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 425 | 517 | 397 | 403 | 498 | 492 |
| `v2026.6-18`, `--jobs 4` | 290 | 324 | 268 | 276 | 320 | 317 |
| `v2026.6-37`, `--jobs 1` | 491 | 579 | 486 | 492 | 604 | 596 |
| `v2026.6-37`, `--jobs 4` | 280 | 311 | 268 | 278 | 328 | 323 |
| `v2026.6-38`, `--jobs 1` | 314 | 350 | 329 | 329 | 418 | 420 |
| `v2026.6-38`, `--jobs 4` | 171 | 189 | 178 | 178 | 257 | 259 |
| `v2026.6-39`, `--jobs 1` | 319 | 353 | 337 | 337 | 453 | 456 |
| `v2026.6-39`, `--jobs 4` | 185 | 192 | 181 | 182 | 267 | 267 |
| `v2026.6-40`, `--jobs 1` | 320 | 355 | 339 | 338 | 455 | 461 |
| `v2026.6-40`, `--jobs 4` | 175 | 186 | 182 | 183 | 269 | 270 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | Xeon 6973P-C | Xeon 6973P-C | Xeon 6975P-C | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 371 | 339 | 342 | 340 | 456 | 461 |
| 2 | 334 | 335 | 347 | 342 | 464 | 468 |
| 3 | 447 | 444 | 471 | 457 | 656 | 663 |
| 4 | 551 | 548 | 513 | 508 | 774 | 782 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Only upstream Goose keeps its compiled runtime between builds.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.6 | 7.9 | 174.7 | 80.0 | 3,156 |
| sieve | 5.3 | 9.8 | 244.2 | 116.4 | 4,087 |
| sudoku | 5.5 | 10.5 | 218.2 | 121.9 | 4,493 |
| vm | 5.7 | 11.1 | 250.4 | 129.3 | 7,532 |
| life | 5.5 | 11.5 | 250.4 | 163.0 | 5,511 |
| tour | 4.3 | 11.9 | 373.6 | 132.3 | 7,518 |
| maze | 5.8 | 12.3 | 312.0 | 171.8 | 7,395 |
| sorting | 6.7 | 15.7 | 509.0 | 298.1 | 14,987 |

## What was measured

- `goose-to-wasm-v2026.6-40-linux-x64.tar.gz`, SHA-256 `a403f6e2a02e4fdeb5cc3b96187b6ff8bf26b0457ecd24e3dfb529a75a01b5d0`
- `wtime-aot-v0.18.64-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `f6e4558d54bc3c5685dcefefd57b246b3f464a2d158b866e3129b80c4e23aa08`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-37-linux-x64.tar.gz`, SHA-256 `20c57ea9def5ac68da7521bdf53628f5366e8768d2f73b4cd551da5e12e79f41`
- `goose-to-wasm-v2026.6-38-linux-x64.tar.gz`, SHA-256 `efbd468fbd2cc6e44edb5dd160ad1f7e76eba443af3b6c393efabb214ffcbb9c`
- `goose-to-wasm-v2026.6-39-linux-x64.tar.gz`, SHA-256 `643527c1bb8d3341c37cb0888b392337433d6478f106ddb5172ba13db691d7e6`
