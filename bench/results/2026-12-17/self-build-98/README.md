# Compiling goosew with four toolchains

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with the [goosew v2026.6-9 Linux download](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-9) and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times

| Build path | Xeon 6975P-C | Speedup | EPYC 7763 | Speedup |
| --- | ---: | ---: | ---: | ---: |
| Direct Wasm64 | 403.4 ms | 872× | 459.1 ms | 1,120× |
| `goosew` + wtime-aot | 1.68 s | 210× | 2.19 s | 235× |
| `goosew` + Clang | 38.57 s | 9.1× | 67.43 s | 7.6× |
| Upstream Goose + Clang | 351.71 s | 1× | 514.21 s | 1× |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. The [two Ubuntu 24.04 guests](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50122257619) each had four vCPUs. The measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an Intel Xeon 6975P-C. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an AMD EPYC 7763. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).

## What each path builds

All four used `-O2` and the same frozen standard library. We disabled the goosew daemon. Each timed build started a fresh process.

- **Direct Wasm** compiled to a portable Wasm64 module. **goosew + wtime-aot** compiled through Wasm64 to a standalone Linux x64 executable using the in-process wtime-aot library. Both used automatic jobs and 4,194,304 maximum pages. After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **goosew + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects had to be built. Timing stopped after linking, before execution. The raw files also retain unchanged rebuilds, excluded from the comparison.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8. Both paths through Clang used the same compiler binary on each guest. The [reference script](../compiler-pages/reference.py) built the same small example first to prime the runtime. One upstream build per host gives a point of comparison without an estimate of its variance.

We checked background load for 350 ms before starting each pair or native build. A timed build could average at most 0.5 other busy logical CPUs. If either member of a pair exceeded the limit, we rejected both. All 24 pairs, six Clang builds and two upstream builds met the limit.

We ran one copy of each byte-identical Wasm and wtime-aot output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. All four paths reproduced the reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`. Repeated direct and wtime-aot builds also had to produce byte-identical artifacts within each run.

## Reproduce

Use the [workflow](hosted.yml) for the exact download hashes and commands. The [measurement script](measure.py) reuses the repository's [frozen inputs](../direct-wasm64/baseline.py) and [Clang timing boundary](../../2026-12-16/native-c/driver.py). The archived workflow ran on a temporary branch with a compressed copy of the wtime-aot library. To prepare it from the pinned [Rust project](../../../../host/wtime-aot-ffi/Cargo.toml), run these commands from the repository root on Linux x64.

```sh
rustup run 1.99.1 cargo build --locked --release --manifest-path host/wtime-aot-ffi/Cargo.toml
mkdir -p pair
gzip -cn host/wtime-aot-ffi/target/release/libgoose_wtime_aot.so > pair/libgoose_wtime_aot.so.gz
```

The measured library used wtime revision `d318013ea4863676addffbe58f77108d2a53c314`. The workflow checks the uncompressed binary hash. Record a different build as a separate experiment. Run `python3 bench/readme_charts.py --check` to verify the committed chart against the raw results.
