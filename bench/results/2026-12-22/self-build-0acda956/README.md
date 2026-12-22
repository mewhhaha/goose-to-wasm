# Compiling goosew with four toolchains (`main 0acda956`)

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with a verified, Clang-23 PGO Linux x64 source build of `goosew` at `main` [`0acda956`](https://github.com/mewhhaha/goose-to-wasm/commit/0acda95657ed0412822aef1d478d4c0a9377d6ff) (following the four-batch compilation speedup campaign and restoring all-thread `MADV_HUGEPAGE` on `madvise` kernels) and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times (six GitHub Actions runners)

The hero chart compares the Zen 3 and Zen 5 AMD runners (`EPYC 7763` on runner 1 and `EPYC 9V45` on runner 6); all six runners from the same [workflow run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51050286234) are recorded below.

| Build path | EPYC 9V45 (R6) | EPYC 9V45 (R3) | EPYC 9V74 (R2) | EPYC 7763 (R1) | EPYC 7763 (R5) | EPYC 7763 (R4) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 219.4 ms (**1,173×**) | 231.8 ms (**1,146×**) | 267.4 ms (**1,445×**) | 307.3 ms (**1,645×**) | 318.5 ms (**1,601×**) | 322.3 ms (**1,603×**) |
| Direct Wasm64 (`--jobs 1`) | 326.1 ms (**789×**) | 359.6 ms (**738×**) | 425.1 ms (**909×**) | 482.4 ms (**1,048×**) | 496.3 ms (**1,027×**) | 492.8 ms (**1,048×**) |
| `goosew` + wtime-aot | 1.07 s (**241×**) | 1.11 s (**239×**) | 1.38 s (**279×**) | 1.73 s (**293×**) | 1.75 s (**291×**) | 1.77 s (**292×**) |
| `goosew` + Clang | 24.27 s (**10.6×**) | 25.30 s (**10.5×**) | 36.17 s (**10.7×**) | 51.15 s (**9.9×**) | 52.80 s (**9.7×**) | 52.61 s (**9.8×**) |
| Upstream Goose + Clang | 257.23 s (1×) | 265.54 s (1×) | 386.32 s (1×) | 505.45 s (1×) | 509.86 s (1×) | 516.44 s (1×) |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. All six Ubuntu 24.04 guests had four vCPUs. Measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an AMD EPYC 7763. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an AMD EPYC 9V74. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).
- Runner 3 used an AMD EPYC 9V45. See the [goosew samples](goosew-3.json) and [upstream reference](upstream-3.json).
- Runner 4 used an AMD EPYC 7763. See the [goosew samples](goosew-4.json) and [upstream reference](upstream-4.json).
- Runner 5 used an AMD EPYC 7763. See the [goosew samples](goosew-5.json) and [upstream reference](upstream-5.json).
- Runner 6 used an AMD EPYC 9V45. See the [goosew samples](goosew-6.json) and [upstream reference](upstream-6.json).

## What each path builds

All paths used `-O2` and the same frozen standard library (`aeb051c4d6aace8fea3663910425b069433c6cba`). We disabled the `goosew` daemon, and each timed build started a fresh process.

- **Compiler under test** (`b2fc1d7585612147f083fe79e485f215a91c47c6523e7e15c1ebae9e173f3e1f`): built from verified fixed-point `main` `0acda956` sources (`seed_c` `6a71ad1a5a7f7329ab2509be5d965893324a4135ba67908c80520db7ad1b1878`, `compiler_regions.c` `1827ddb7a4df48a2ad843b5e4ae77c979e538125d58f554b2a14f5937cba1c3f`) on Ubuntu 24.04 using Clang 23.1.8, `selfhost/bootstrap.py --verify --jobs 4`, `scripts/train_bootstrap_profile.py --preview-build`, and `scripts/bootstrap.py --verify` (`fixed_point: true`, `profile_used: true`, `seed_matches_sources: true`; see [build-report.json](build-report.json)).
- **Direct Wasm (`--jobs auto`)** compiled with the default portable pooled multi-memory layout to a byte-identical Wasm64 module (`249b20871c706b1f5c3d29c5b8403f4e8c899e79fa0bfe7d6810a671a57652dd`, 8,600,833 bytes — 14.0% smaller than `v2026.6-12`'s 10,005,955 bytes) while also checking and emitting 1,204 redundant-cast warnings on the frozen `aeb051c4` sources (`stderr` redirected to `/dev/null`).
- **`goosew` + wtime-aot** compiled through the default sparse Wasm64 AOT stack layout with an explicit `--wasm-stack-reserve 256M` override (above the 64 MiB default per-stack stride, required for the 82k-LOC compiler self-rebuild) to a standalone Linux x64 executable using the in-process `libgoose_wtime_aot.so` library (`f2c13f0a439c3a3f22d5e0bff49f8e245763b5185567dcdeae1117aaf33b5ec1`, built with Rust 1.99.1 from pinned `wtime-aot` revision `d318013ea4863676addffbe58f77108d2a53c314`): `83b131a02095e80a64d6aa3a37a8be86ac7144df8ad2f63b39881413a71c8597` (16,262,984 bytes) on AVX-512 guests (`EPYC 9V45` / `9V74`) and `815fc92c7bf5c523e2e7b7136d39fb5e22eaf20312acec9b5bbbc8813f72ebff` (16,268,136 bytes) on AVX2 guests (`EPYC 7763`) — 14.9% smaller than `v2026.6-12`'s 19,119,352 bytes. After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **Direct Wasm (`--jobs 1`)** ran 12 additional quiet single-core builds on each guest (`single_core_trials`), producing the same byte-identical Wasm64 module (`249b2087...`).
- **`goosew` + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects were compiled fresh, and timing stopped after linking.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8 via the [reference script](../../2026-12-17/compiler-pages/reference.py), priming the runtime on the same small example. Both Clang paths verified the identical Clang 23.1.8 binary on each guest (`clang_sha256`).

We checked background load for 350 ms before starting each pair, single-core trial, or native build. A timed build could average at most 0.5 other busy logical CPUs (`other_cpus` stayed within `0.03–0.04` on the upstream builds and `<= 0.22` across all paired trials). All 72 paired builds, 72 single-core builds, 18 Clang builds, and 6 upstream builds passed the quiet threshold without rejection.

We ran one copy of each byte-identical Wasm and `wtime-aot` output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. Every path on all six runners reproduced the frozen reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`.

## Rejected experiment preserved: worker-thread THP gating (`4710c372`)

Before restoring all-thread `MADV_HUGEPAGE` in `0acda956`, we ran the identical six-runner workflow on `4710c372` ([workflow run `51044958493`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51044958493), raw samples preserved in [rejected-4710c372/](rejected-4710c372/), compiler `8da78b0cf9b1aecb11befea01f6d5f961783f4eee4ca9cbdc0dc5ee18dd0ad56`, `compiler_regions.c` `e1290570...`), where `d37225f1` restricted `MADV_HUGEPAGE` to the main thread (`gettid() == getpid()`).

On local Linux hosts with `transparent_hugepage=always`, worker threads still received transparent huge pages past the initial 2 MiB window, masking the effect (`251.0 ms` vs `v2026.6-12` `273.1 ms` on Ryzen). On Ubuntu 24.04 GitHub Actions guests (`transparent_hugepage=madvise`), gating `MADV_HUGEPAGE` by thread stripped 2 MiB huge pages from the overlapped Optimizer/Emit worker and parallel Lifetimes/Emit workers; across separate six-runner guest allocations of the same EPYC CPU families, `--jobs auto` ran 40–95 ms slower than with all-thread `MADV_HUGEPAGE` even as single-core, `wtime-aot`, and Clang improved:

| Build path (`4710c372`, worker THP off) | Xeon 6973P-C (R2) | Xeon 6975P-C (R3) | Xeon 8370C (R5) | EPYC 9V45 (R1) | EPYC 9V74 (R4) | EPYC 7763 (R6) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 312.3 ms (1,084×) | 320.1 ms (1,112×) | 373.6 ms (1,205×) | 314.6 ms (912×) | 332.0 ms (1,141×) | 374.9 ms (1,339×) |
| Direct Wasm64 (`--jobs 1`) | 420.6 ms (805×) | 440.0 ms (809×) | 517.4 ms (870×) | 399.2 ms (719×) | 410.2 ms (924×) | 485.1 ms (1,035×) |
| `goosew` + wtime-aot | 1.36 s (248×) | 1.39 s (257×) | 1.81 s (248×) | 1.28 s (223×) | 1.43 s (265×) | 1.80 s (279×) |
| `goosew` + Clang | 29.66 s (11.4×) | 31.03 s (11.5×) | 46.05 s (9.8×) | 28.55 s (10.0×) | 35.24 s (10.8×) | 52.00 s (9.7×) |
| Upstream Goose + Clang | 338.67 s (1×) | 355.82 s (1×) | 450.23 s (1×) | 286.89 s (1×) | 378.87 s (1×) | 501.97 s (1×) |

Across separate six-runner guest allocations of the same EPYC families, restoring the 512 KiB prefix policy for all threads in `0acda956` coincided with `--jobs auto` dropping from `314.6 ms` to **`219.4–231.8 ms`** on `EPYC 9V45`, from `332.0 ms` to **`267.4 ms`** on `EPYC 9V74`, and from `374.9 ms` to **`307.3–322.3 ms`** on `EPYC 7763`, while `wtime-aot` fell to **`1.07–1.77 s`** (`239–293×`).

## Reproduce

Use the [workflow](hosted.yml) and [measurement script](measure.py) for the exact toolchain pins, preview PGO training commands, and hash checks. Run `python3 bench/readme_charts.py --check` to verify [self_build_release.svg](../../../charts/self_build_release.svg) against these JSON files.
