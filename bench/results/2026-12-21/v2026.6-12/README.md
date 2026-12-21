# Compiling goosew with four toolchains (`v2026.6-12`)

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with a verified, Clang-23 PGO Linux x64 build of `goosew v2026.6-12` (Snapshot 101) and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times (six GitHub Actions runners)

The hero chart compares the two newest-generation Intel and AMD runners (`Xeon 6973P-C` on runner 5 and `EPYC 9V45` on runner 6); all six runners from the same [workflow run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/50695810916) are recorded below.

| Build path | Xeon 6973P-C (R5) | EPYC 9V45 (R6) | EPYC 9V45 (R1) | EPYC 9V74 (R3) | EPYC 9V74 (R4) | EPYC 7763 (R2) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 353.4 ms (**1,002×**) | 238.6 ms (**1,131×**) | 275.3 ms (**1,036×**) | 282.4 ms (**1,352×**) | 281.5 ms (**1,391×**) | 334.0 ms (**1,505×**) |
| Direct Wasm64 (`--jobs 1`) | 529.5 ms (**669×**) | 346.6 ms (**778×**) | 382.6 ms (**745×**) | 413.4 ms (**924×**) | 422.7 ms (**926×**) | 482.0 ms (**1,043×**) |
| `goosew` + wtime-aot | 1.71 s (**207×**) | 1.33 s (**203×**) | 1.41 s (**202×**) | 1.64 s (**233×**) | 1.64 s (**239×**) | 2.05 s (**245×**) |
| `goosew` + Clang | 32.81 s (**10.8×**) | 26.60 s (**10.1×**) | 30.01 s (**9.5×**) | 38.25 s (**10.0×**) | 36.76 s (**10.7×**) | 53.10 s (**9.5×**) |
| Upstream Goose + Clang | 354.27 s (1×) | 269.75 s (1×) | 285.08 s (1×) | 381.84 s (1×) | 391.58 s (1×) | 502.64 s (1×) |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. All six Ubuntu 24.04 guests had four vCPUs. Measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an AMD EPYC 9V45. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an AMD EPYC 7763. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).
- Runner 3 used an AMD EPYC 9V74. See the [goosew samples](goosew-3.json) and [upstream reference](upstream-3.json).
- Runner 4 used an AMD EPYC 9V74. See the [goosew samples](goosew-4.json) and [upstream reference](upstream-4.json).
- Runner 5 used an Intel Xeon 6973P-C. See the [goosew samples](goosew-5.json) and [upstream reference](upstream-5.json).
- Runner 6 used an AMD EPYC 9V45. See the [goosew samples](goosew-6.json) and [upstream reference](upstream-6.json).

## What each path builds

All paths used `-O2` and the same frozen standard library (`aeb051c4d6aace8fea3663910425b069433c6cba`). We disabled the `goosew` daemon, and each timed build started a fresh process.

- **Compiler under test** (`cdb53b45746e0ddcc660cf6c3f2c5f19e25f697477821e7afe2addb137efd4bc`): built from the frozen `v2026.6-12` seed (`7ac5c100905234d97081189fdd1eee86b16914a4f9b9981cfce1647c714b433d`) on Ubuntu 24.04 using Clang 23.1.8, `scripts/train_bootstrap_profile.py`, and `scripts/bootstrap.py --verify` (`fixed_point: true`, `profile_used: true`, `seed_matches_sources: true`; see [build-report.json](build-report.json)).
- **Direct Wasm (`--jobs auto`)** compiled to a portable Wasm64 module (`6fdec33bb6cda67e4c1ca746e7768989661b1a586726b010f9410c1f0051b2aa`, 10,005,955 bytes). **`goosew` + wtime-aot** compiled through Wasm64 to a standalone Linux x64 executable (`c718d7bb28b8c65c735d72e84058f59ef3cf8e19673f9a5e5b582bec87e1f520`, 19,119,352 bytes) using the in-process `libgoose_wtime_aot.so` library (`f2c13f0a439c3a3f22d5e0bff49f8e245763b5185567dcdeae1117aaf33b5ec1`, built with Rust 1.99.1 from pinned `wtime-aot` revision `d318013ea4863676addffbe58f77108d2a53c314`). After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **Direct Wasm (`--jobs 1`)** ran 12 additional quiet single-core builds on each guest (`single_core_trials`), producing the same byte-identical Wasm64 module (`6fdec33b...`).
- **`goosew` + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects were compiled fresh, and timing stopped after linking.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8 via the [reference script](../../2026-12-17/compiler-pages/reference.py), priming the runtime on the same small example. Both Clang paths used the identical Clang 23.1.8 and LLD 23.1.8 binaries on each guest.

We checked background load for 350 ms before starting each pair, single-core trial, or native build. A timed build could average at most 0.5 other busy logical CPUs (`other_cpus` stayed within `0.02–0.04` on the upstream builds). All 72 paired builds, 72 single-core builds, 18 Clang builds, and 6 upstream builds passed the quiet threshold without rejection.

We ran one copy of each byte-identical Wasm and `wtime-aot` output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. Every path on all six runners reproduced the frozen reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`.

## Reproduce

Use the [workflow](hosted.yml) and [measurement script](measure.py) for the exact toolchain pins, PGO training commands, and hash checks. Run `python3 bench/readme_charts.py --check` to verify [self_build_release.svg](../../../charts/self_build_release.svg) against these JSON files.
