# Building goosew with `goosew v2026.6-38` and `wtime-aot v0.18.63`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/53202947079) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V45 | Xeon 6975P-C | EPYC 9V74 | EPYC 9V74 | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 173 ms (1,697×) | 176 ms (2,006×) | 197 ms (1,902×) | 206 ms (1,866×) | 258 ms (1,955×) | 258 ms (1,966×) |
| Direct Wasm64, `--jobs 1` | 302 ms (974×) | 328 ms (1,073×) | 336 ms (1,118×) | 352 ms (1,093×) | 420 ms (1,199×) | 421 ms (1,205×) |
| Direct Wasm64, `--jobs 2` | 196 ms (1,501×) | 202 ms (1,740×) | 216 ms (1,741×) | 225 ms (1,706×) | 268 ms (1,876×) | 271 ms (1,876×) |
| Direct Wasm64, `--jobs 3` | 185 ms (1,591×) | 187 ms (1,879×) | 203 ms (1,847×) | 213 ms (1,808×) | 267 ms (1,885×) | 269 ms (1,890×) |
| Direct Wasm64, `--jobs 4` | 172 ms (1,707×) | 176 ms (2,006×) | 198 ms (1,893×) | 206 ms (1,861×) | 258 ms (1,956×) | 258 ms (1,967×) |
| `goosew` + `wtime-aot` | 353 ms (833×) | 379 ms (930×) | 418 ms (898×) | 431 ms (892×) | 565 ms (891×) | 564 ms (901×) |
| `goosew` + Clang | 27.4 s (11×) | 29.0 s (12×) | 32.9 s (11×) | 35.9 s (11×) | 49.7 s (10×) | 49.6 s (10×) |
| Upstream Goose + Clang | 293.7 s | 352.1 s | 375.5 s | 384.3 s | 503.8 s | 507.8 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Earlier releases on the same runners

Milliseconds for the Direct Wasm64 build, medians of 12 builds in turns.

| | EPYC 9V45 | Xeon 6975P-C | EPYC 9V74 | EPYC 9V74 | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `v2026.6-18`, `--jobs 1` | 451 | 393 | 403 | 460 | 479 | 486 |
| `v2026.6-18`, `--jobs 4` | 292 | 268 | 258 | 293 | 304 | 309 |
| `v2026.6-35`, `--jobs 1` | 543 | 479 | 486 | 526 | 581 | 589 |
| `v2026.6-35`, `--jobs 4` | 269 | 267 | 253 | 274 | 314 | 314 |
| `v2026.6-36`, `--jobs 1` | 535 | 486 | 485 | 529 | 586 | 590 |
| `v2026.6-36`, `--jobs 4` | 274 | 271 | 254 | 276 | 312 | 315 |
| `v2026.6-37`, `--jobs 1` | 513 | 480 | 485 | 528 | 583 | 587 |
| `v2026.6-37`, `--jobs 4` | 273 | 269 | 254 | 273 | 311 | 318 |
| `v2026.6-38`, `--jobs 1` | 296 | 329 | 335 | 352 | 421 | 420 |
| `v2026.6-38`, `--jobs 4` | 167 | 178 | 197 | 206 | 257 | 257 |

## Separate builds at the same time

Milliseconds until the last of several one-job builds is done, medians of six. With a full processor core for each, all rows would be the same.

| Builds | EPYC 9V45 | Xeon 6975P-C | EPYC 9V74 | EPYC 9V74 | EPYC 7763 | EPYC 7763 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 297 | 333 | 342 | 350 | 418 | 425 |
| 2 | 319 | 332 | 338 | 355 | 424 | 424 |
| 3 | 414 | 451 | 467 | 489 | 605 | 607 |
| 4 | 456 | 502 | 533 | 551 | 727 | 733 |

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 5.1 | 9.2 | 110.9 | 90.7 | 2,218 |
| sieve | 6.2 | 10.8 | 154.1 | 132.8 | 3,149 |
| sudoku | 6.5 | 11.5 | 182.8 | 134.7 | 3,554 |
| vm | 6.7 | 12.0 | 223.6 | 141.8 | 6,122 |
| life | 6.4 | 12.3 | 331.1 | 182.0 | 4,570 |
| tour | 5.8 | 13.4 | 277.5 | 146.0 | 6,547 |
| maze | 6.9 | 13.1 | 297.3 | 192.4 | 6,319 |
| sorting | 7.8 | 16.7 | 488.4 | 330.3 | 14,305 |

## What was measured

- `goose-to-wasm-v2026.6-38-linux-x64.tar.gz`, SHA-256 `efbd468fbd2cc6e44edb5dd160ad1f7e76eba443af3b6c393efabb214ffcbb9c`
- `wtime-aot-v0.18.63-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `2577af0611e053954de552afbad53d6d75e70f4e58cb569db30237afb8bc2685`
- `goose-to-wasm-v2026.6-18-linux-x64.tar.gz`, SHA-256 `39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`
- `goose-to-wasm-v2026.6-35-linux-x64.tar.gz`, SHA-256 `3031d5fd6b13976c18bf4c27ea1fca973a9f5c173fd15617305a548939081695`
- `goose-to-wasm-v2026.6-36-linux-x64.tar.gz`, SHA-256 `7403a44f0db40691173e7d945a12ac78a9dacb7b3060af8ee2fb0f126f00de6d`
- `goose-to-wasm-v2026.6-37-linux-x64.tar.gz`, SHA-256 `20c57ea9def5ac68da7521bdf53628f5366e8768d2f73b4cd551da5e12e79f41`
