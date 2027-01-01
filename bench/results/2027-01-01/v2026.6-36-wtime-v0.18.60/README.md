# Building goosew with `goosew v2026.6-36` and `wtime-aot v0.18.60`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/53072113798) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V74 | EPYC 9V74 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 255 ms (1,478×) | 258 ms (1,472×) | 262 ms (1,461×) | 274 ms (1,271×) | 315 ms (1,590×) | 316 ms (1,581×) |
| Direct Wasm64, `--jobs 1` | 486 ms (775×) | 500 ms (760×) | 506 ms (755×) | 495 ms (705×) | 584 ms (857×) | 588 ms (849×) |
| Direct Wasm64, `--jobs 2` | 294 ms (1,281×) | 297 ms (1,279×) | 300 ms (1,274×) | 324 ms (1,076×) | 358 ms (1,398×) | 358 ms (1,396×) |
| Direct Wasm64, `--jobs 3` | 258 ms (1,458×) | 259 ms (1,470×) | 261 ms (1,466×) | 282 ms (1,238×) | 321 ms (1,560×) | 322 ms (1,550×) |
| Direct Wasm64, `--jobs 4` | 256 ms (1,472×) | 258 ms (1,475×) | 263 ms (1,455×) | 276 ms (1,263×) | 318 ms (1,573×) | 317 ms (1,574×) |
| `goosew` + `wtime-aot` | 616 ms (611×) | 615 ms (618×) | 618 ms (618×) | 597 ms (584×) | 821 ms (610×) | 823 ms (607×) |
| `goosew` + Clang | 32.8 s (11×) | 33.5 s (11×) | 34.2 s (11×) | 28.4 s (12×) | 49.3 s (10×) | 49.1 s (10×) |
| Upstream Goose + Clang | 376.7 s | 380.2 s | 382.2 s | 348.7 s | 501.0 s | 499.1 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V74 | EPYC 9V74 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 401 | 417 | 425 | 411 | 476 | 482 |
| `v2026.6-18`, `--jobs 4` | 259 | 266 | 266 | 272 | 308 | 309 |
| `v2026.6-33`, `--jobs 1` | 486 | 498 | 504 | 494 | 582 | 585 |
| `v2026.6-33`, `--jobs 4` | 257 | 257 | 261 | 272 | 317 | 316 |
| `v2026.6-34`, `--jobs 1` | 486 | 500 | 504 | 486 | 580 | 585 |
| `v2026.6-34`, `--jobs 4` | 254 | 258 | 263 | 276 | 313 | 315 |
| `v2026.6-35`, `--jobs 1` | 485 | 499 | 504 | 491 | 582 | 585 |
| `v2026.6-35`, `--jobs 4` | 256 | 259 | 259 | 275 | 317 | 315 |
| `v2026.6-36`, `--jobs 1` | 485 | 500 | 503 | 492 | 582 | 588 |
| `v2026.6-36`, `--jobs 4` | 257 | 257 | 260 | 272 | 315 | 315 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V74 | EPYC 9V74 | EPYC 9V74 | Xeon 6975P-C | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 487 | 508 | 501 | 501 | 586 | 585 |
| 2 | 509 | 527 | 518 | 536 | 605 | 601 |
| 3 | 667 | 681 | 678 | 718 | 810 | 805 |
| 4 | 807 | 841 | 794 | 802 | 924 | 923 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.3 | 8.3 | 110.3 | 88.6 | 589 |
| sieve | 5.5 | 12.6 | 154.8 | 129.7 | 5,093 |
| sudoku | 5.6 | 12.8 | 182.9 | 134.4 | 5,201 |
| vm | 5.5 | 12.5 | 221.6 | 143.1 | 11,037 |
| life | 5.7 | 14.4 | 330.0 | 183.0 | 8,647 |
| tour | 6.0 | 16.0 | 273.3 | 144.7 | 15,889 |
| maze | 6.4 | 14.3 | 292.7 | 190.8 | 10,013 |
| sorting | 9.4 | 20.4 | 481.2 | 330.3 | 26,259 |

## What was measured

- `goose-to-wasm-v2026.6-36-linux-x64.tar.gz`, SHA-256 `7403a44f0db40691173e7d945a12ac78a9dacb7b3060af8ee2fb0f126f00de6d`
- `wtime-aot-v0.18.60-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `18b425dacc0cff00fdea3bbe39af4a8a5bd81cdc9bd20dd20ea66c682201ae45`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-33-linux-x64.tar.gz`, SHA-256 `8bcda537278794b9d133512889b7272eed0ae649f2f3053108d88e77cc606919`
- `goose-to-wasm-v2026.6-34-linux-x64.tar.gz`, SHA-256 `9abc61139cf2efe3eeb2a1800fade9225e68623037ec4792c837dda31b7f15a9`
- `goose-to-wasm-v2026.6-35-linux-x64.tar.gz`, SHA-256 `3031d5fd6b13976c18bf4c27ea1fca973a9f5c173fd15617305a548939081695`
