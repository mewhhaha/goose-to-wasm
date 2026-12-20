# Compiling goosew with four toolchains (`02b015b7`)

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with a verified, Clang-23 PGO Linux x64 build of `goosew` at commit `02b015b7` and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times (four GitHub Actions runners)

The hero chart compares the two newest-generation Intel and AMD runners (`Xeon 6973P-C` and `EPYC 9V45`); all four runners from the same [workflow run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50665475675) are recorded below.

| Build path | Xeon 6973P-C | Speedup | EPYC 9V45 | Speedup | Xeon 8370C | Speedup | EPYC 9V74 | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 351.0 ms | 998× | 256.8 ms | 1,054× | 375.2 ms | 1,179× | 294.8 ms | 1,307× |
| Direct Wasm64 (`--jobs 1`) | 545.5 ms | 642× | 381.0 ms | 710× | 522.5 ms | 846× | 444.2 ms | 867× |
| `goosew` + wtime-aot | 1.64 s | 213× | 1.38 s | 197× | 2.10 s | 211× | 1.66 s | 233× |
| `goosew` + Clang | 33.34 s | 10.5× | 29.00 s | 9.3× | 48.27 s | 9.2× | 39.01 s | 9.9× |
| Upstream Goose + Clang | 350.26 s | 1× | 270.57 s | 1× | 442.29 s | 1× | 385.29 s | 1× |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. All four Ubuntu 24.04 guests had four vCPUs. Measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an Intel Xeon 6973P-C. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an AMD EPYC 9V45. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).
- Runner 3 used an Intel Xeon Platinum 8370C. See the [goosew samples](goosew-3.json) and [upstream reference](upstream-3.json).
- Runner 4 used an AMD EPYC 9V74. See the [goosew samples](goosew-4.json) and [upstream reference](upstream-4.json).

## What each path builds

All paths used `-O2` and the same frozen standard library (`aeb051c4d6aace8fea3663910425b069433c6cba`). We disabled the `goosew` daemon, and each timed build started a fresh process.

- **Compiler under test** (`e744d490b5c695831b826c48407983d708f990c694757001bc977de9328c60ed`): built from `02b015b7` on Ubuntu 24.04 using Clang 23.1.8, `scripts/train_bootstrap_profile.py --preview-build`, and `scripts/bootstrap.py --verify` (`fixed_point: true`, `profile_used: true`, `seed_matches_sources: true`; see [build-report.json](build-report.json)).
- **Direct Wasm (`--jobs auto`)** compiled to a portable Wasm64 module (`6fdec33bb6cda67e4c1ca746e7768989661b1a586726b010f9410c1f0051b2aa`). **`goosew` + wtime-aot** compiled through Wasm64 to a standalone Linux x64 executable using the in-process `libgoose_wtime_aot.so` library (`f2c13f0a439c3a3f22d5e0bff49f8e245763b5185567dcdeae1117aaf33b5ec1`, built with Rust 1.99.1 from pinned `wtime-aot` revision `d318013ea4863676addffbe58f77108d2a53c314`). After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **Direct Wasm (`--jobs 1`)** ran 12 additional quiet single-core builds on each guest (`single_core_trials`), producing the same byte-identical Wasm64 module (`6fdec33b...`).
- **`goosew` + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects were compiled fresh, and timing stopped after linking.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8 via the [reference script](../../2026-12-17/compiler-pages/reference.py), priming the runtime on the same small example. Both Clang paths used the identical Clang 23.1.8 and LLD 23.1.8 binaries on each guest.

We checked background load for 350 ms before starting each pair, single-core trial, or native build. A timed build could average at most 0.5 other busy logical CPUs (`other_cpus` stayed within `0.02–0.03` on the upstream builds). All 48 paired builds, 48 single-core builds, 12 Clang builds, and 4 upstream builds passed the quiet threshold without rejection.

We ran one copy of each byte-identical Wasm and `wtime-aot` output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. Every path on all four runners reproduced the frozen reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`.

## Reproduce

Use the [workflow](hosted.yml) and [measurement script](measure.py) for the exact toolchain pins, PGO training commands, and hash checks. Run `python3 bench/readme_charts.py --check` to verify [self_build_release.svg](../../../charts/self_build_release.svg) against these JSON files.
