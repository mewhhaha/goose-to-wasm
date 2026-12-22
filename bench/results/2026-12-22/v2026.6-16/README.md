# Compiling goosew with four toolchains (`v2026.6-16`)

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with the published, verified Clang-23 PGO Linux x64 release of [`goosew v2026.6-16`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-16) (Snapshot 105) and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times (six GitHub Actions runners)

The hero chart compares the fastest Intel and AMD runners from this run (`Xeon 8573C` on runner 4 and `EPYC 9V45` on runner 3); all six runners from the same [workflow run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51071090579) are recorded below.

| Build path | Xeon 8573C (R4) | EPYC 9V45 (R3) | EPYC 7763 (R5) | Xeon 8573C (R1) | Xeon 8573C (R6) | Xeon 8573C (R2) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 287.5 ms (**1,310×**) | 247.6 ms (**1,173×**) | 313.1 ms (**1,613×**) | 351.1 ms (**1,220×**) | 364.3 ms (**1,217×**) | 377.1 ms (**1,201×**) |
| Direct Wasm64 (`--jobs 1`) | 412.6 ms (**913×**) | 383.6 ms (**757×**) | 493.1 ms (**1,024×**) | 559.2 ms (**766×**) | 583.9 ms (**759×**) | 614.2 ms (**737×**) |
| `goosew` + wtime-aot | 1.54 s (**245×**) | 1.19 s (**243×**) | 1.74 s (**290×**) | 1.77 s (**243×**) | 1.83 s (**242×**) | 1.87 s (**242×**) |
| `goosew` + Clang | 35.65 s (**10.6×**) | 27.99 s (**10.4×**) | 52.06 s (**9.7×**) | 41.17 s (**10.4×**) | 42.68 s (**10.4×**) | 44.48 s (**10.2×**) |
| Upstream Goose + Clang | 376.54 s (1×) | 290.38 s (1×) | 505.05 s (1×) | 428.41 s (1×) | 443.29 s (1×) | 452.86 s (1×) |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. All six Ubuntu 24.04 guests had four vCPUs. Measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).
- Runner 3 used an AMD EPYC 9V45. See the [goosew samples](goosew-3.json) and [upstream reference](upstream-3.json).
- Runner 4 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-4.json) and [upstream reference](upstream-4.json).
- Runner 5 used an AMD EPYC 7763. See the [goosew samples](goosew-5.json) and [upstream reference](upstream-5.json).
- Runner 6 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-6.json) and [upstream reference](upstream-6.json).

## What each path builds

All paths used `-O2` and the same frozen standard library (`aeb051c4d6aace8fea3663910425b069433c6cba`). We disabled the `goosew` daemon, and each timed build started a fresh process.

- **Compiler under test** (`aaf1af32a9f65e3cb189d1ce075982ca3854b4e41909d165781b9345c1b81a6b`): extracted from the published `goose-to-wasm-v2026.6-16-linux-x64.tar.gz` archive (`ef8d2bfd941567ee4792a8caaef798d2a094f944893af7779b5bd0cfe6c1e87b`), built by the release workflow from Snapshot 105 seed `0a17070b9f43a5fb81170929fdff386765e8e1c904f5f48575c7cff1e63b98ff` on Ubuntu 24.04 using Clang 23.1.8 (`fixed_point: true`, `profile_used: true`; see [build-info.json](build-info.json)).
- **Direct Wasm (`--jobs auto`)** compiled with the default portable pooled multi-memory layout to a byte-identical Wasm64 module (`249b20871c706b1f5c3d29c5b8403f4e8c899e79fa0bfe7d6810a671a57652dd`, 8,600,833 bytes — 14.0% smaller than `v2026.6-12`'s 10,005,955 bytes) while also checking and emitting 1,204 redundant-cast warnings on the frozen `aeb051c4` sources (`stderr` redirected to `/dev/null`).
- **`goosew` + wtime-aot** compiled through the default sparse Wasm64 AOT stack layout with an explicit `--wasm-stack-reserve 256M` override (above the 64 MiB default per-stack stride, required for the 82k-LOC compiler self-rebuild) to a standalone Linux x64 executable using the in-process `libgoose_wtime_aot.so` library (`f2c13f0a439c3a3f22d5e0bff49f8e245763b5185567dcdeae1117aaf33b5ec1`, built with Rust 1.99.1 from pinned `wtime-aot` revision `d318013ea4863676addffbe58f77108d2a53c314`): `83b131a02095e80a64d6aa3a37a8be86ac7144df8ad2f63b39881413a71c8597` (16,262,984 bytes) on AVX-512 guests (`Xeon 8573C` and `EPYC 9V45`) and `815fc92c7bf5c523e2e7b7136d39fb5e22eaf20312acec9b5bbbc8813f72ebff` (16,268,136 bytes) on AVX2 guests (`EPYC 7763`) — 14.9% smaller than `v2026.6-12`'s 19,119,352 bytes. After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **Direct Wasm (`--jobs 1`)** ran 12 additional quiet single-core builds on each guest (`single_core_trials`), producing the same byte-identical Wasm64 module (`249b2087...`).
- **`goosew` + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects were compiled fresh, and timing stopped after linking.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8 via the [reference script](../../2026-12-17/compiler-pages/reference.py), priming the runtime on the same small example. Both Clang paths verified the identical Clang 23.1.8 binary on each guest (`clang_sha256`).

We checked background load for 350 ms before starting each pair, single-core trial, or native build. A timed build could average at most 0.5 other busy logical CPUs (`other_cpus` stayed within `0.02–0.04` on the upstream builds and `<= 0.26` across all paired trials). All 72 paired builds, 72 single-core builds, 18 Clang builds, and 6 upstream builds passed the quiet threshold without rejection.

We ran one copy of each byte-identical Wasm and `wtime-aot` output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. Every path on all six runners reproduced the frozen reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`.

## Reproduce

Use the [workflow](hosted.yml) and [measurement script](measure.py) for the exact release archive checksums, toolchain pins, and hash checks. Run `python3 bench/readme_charts.py --check` to verify [self_build_release.svg](../../../charts/self_build_release.svg) against these JSON files.
