# Building goosew with `goosew v2026.6-27` and `wtime-aot v0.18.53`

`python3 bench/readme_charts.py` writes this page and the graphs from the samples beside it. They come from [this run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51794869300) of the workflow [Benchmark a release](../../../../.github/workflows/benchmarks.yml) on six GitHub Actions runners with four vCPUs each. [How to measure a release](../../../README.md#the-graphs-in-the-readme)

## Building the compiler

The source is [goosew at `aeb051c`](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost), 82,100 lines in 27 files. It stays the same from release to release. Times are medians: 12 builds for Direct Wasm and `wtime-aot`, three for Clang and one for upstream Goose v2026.6. The number in brackets is how many times faster than upstream that is on the same runner.

| | EPYC 9V74 | EPYC 9V74 | Xeon 6973P-C | Xeon 6973P-C | EPYC 9V74 | Xeon 8573C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64, `--jobs auto` | 299 ms (1,264×) | 300 ms (1,301×) | 342 ms (1,007×) | 346 ms (1,001×) | 364 ms (1,334×) | 400 ms (1,073×) |
| Direct Wasm64, `--jobs 1` | 543 ms (696×) | 546 ms (716×) | 603 ms (570×) | 622 ms (558×) | 662 ms (734×) | 717 ms (599×) |
| Direct Wasm64, `--jobs 2` | 331 ms (1,142×) | 334 ms (1,170×) | 378 ms (911×) | 390 ms (889×) | 400 ms (1,214×) | 447 ms (960×) |
| Direct Wasm64, `--jobs 3` | 297 ms (1,274×) | 298 ms (1,311×) | 332 ms (1,035×) | 348 ms (996×) | 357 ms (1,363×) | 400 ms (1,075×) |
| Direct Wasm64, `--jobs 4` | 298 ms (1,270×) | 301 ms (1,300×) | 333 ms (1,034×) | 347 ms (1,000×) | 360 ms (1,349×) | 400 ms (1,073×) |
| `goosew` + `wtime-aot` | 639 ms (591×) | 641 ms (610×) | 627 ms (549×) | 641 ms (541×) | 803 ms (605×) | 837 ms (513×) |
| `goosew` + Clang | 34.4 s (11×) | 34.5 s (11×) | 29.4 s (12×) | 29.4 s (12×) | 43.4 s (11×) | 39.3 s (11×) |
| Upstream Goose + Clang | 377.9 s | 390.8 s | 344.1 s | 346.9 s | 485.9 s | 429.5 s |

Every build started a new process without the daemon. The other processes on the machine could use at most 0.5 CPUs meanwhile, or the build was repeated. Direct Wasm and `wtime-aot` gave the same bytes in every round, and each compiler built here made the same Wasm module from the source again.

## Small programs

Milliseconds at `-O2`, the median over the six runners. Clang had its runtime cached.

| | Direct Wasm | `wtime-aot` | `goosew` + Clang | Upstream + Clang | Bytes of Wasm |
| --- | ---: | ---: | ---: | ---: | ---: |
| squares | 3.2 | 7.3 | 110.0 | 88.2 | 589 |
| sieve | 5.4 | 11.3 | 151.7 | 129.0 | 5,096 |
| sudoku | 5.5 | 11.4 | 180.3 | 131.4 | 5,245 |
| vm | 5.4 | 11.7 | 218.4 | 140.2 | 11,385 |
| life | 5.6 | 12.8 | 327.1 | 180.1 | 8,914 |
| tour | 6.0 | 14.4 | 271.7 | 144.7 | 15,995 |
| maze | 6.6 | 13.5 | 290.1 | 189.8 | 10,190 |
| sorting | 9.4 | 18.9 | 496.3 | 326.3 | 26,371 |

## What was measured

- `goose-to-wasm-v2026.6-27-linux-x64.tar.gz`, SHA-256 `12d86008caa5f8c1c936a0f1a5feab4066ccffeb419be3ceca2b97ef97dad640`
- `wtime-aot-v0.18.53-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `843e96faff1f481a9513af1bda4ea819085a739702e15426442db4d7b966ae02`
