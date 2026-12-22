# Compiling goosew with four toolchains (`v2026.6-17`)

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with the published, verified Clang-23 PGO Linux x64 release of [`goosew v2026.6-17`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-17) (Snapshot 106), official [`wtime-aot v0.18.34`](https://github.com/mewhhaha/wtime/releases/tag/v0.18.34) (Goose Edition), and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times (six GitHub Actions runners)

The hero chart compares the fastest Intel and AMD runners from this run (`Xeon 8573C` on runner 6 and `EPYC 7763` on runner 1); all six runners from the same [workflow run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51109520407) are recorded below.

| Build path | Xeon 8573C (R6) | EPYC 7763 (R1) | Xeon 8370C (R3) | EPYC 7763 (R4) | EPYC 7763 (R2) | EPYC 7763 (R5) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 319.1 ms (**1,357×**) | 305.5 ms (**1,647×**) | 332.3 ms (**1,332×**) | 307.5 ms (**1,641×**) | 313.1 ms (**1,605×**) | 327.8 ms (**1,561×**) |
| Direct Wasm64 (`--jobs 1`) | 472.8 ms (**916×**) | 477.3 ms (**1,054×**) | 506.4 ms (**874×**) | 477.3 ms (**1,057×**) | 474.9 ms (**1,058×**) | 518.2 ms (**987×**) |
| `goosew` + `wtime-aot v0.18.34` | 1.41 s (**306×**) | 1.54 s (**326×**) | 1.50 s (**296×**) | 1.54 s (**327×**) | 1.54 s (**327×**) | 1.57 s (**326×**) |
| `goosew` + Clang | 40.87 s (**10.6×**) | 51.88 s (**9.7×**) | 45.00 s (**9.8×**) | 51.84 s (**9.7×**) | 51.28 s (**9.8×**) | 53.18 s (**9.6×**) |
| Upstream Goose + Clang | 433.08 s (1×) | 503.15 s (1×) | 442.72 s (1×) | 504.54 s (1×) | 502.43 s (1×) | 511.63 s (1×) |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. All six Ubuntu 24.04 guests had four vCPUs. Measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an AMD EPYC 7763. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an AMD EPYC 7763. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).
- Runner 3 used an Intel Xeon Platinum 8370C. See the [goosew samples](goosew-3.json) and [upstream reference](upstream-3.json).
- Runner 4 used an AMD EPYC 7763. See the [goosew samples](goosew-4.json) and [upstream reference](upstream-4.json).
- Runner 5 used an AMD EPYC 7763. See the [goosew samples](goosew-5.json) and [upstream reference](upstream-5.json).
- Runner 6 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-6.json) and [upstream reference](upstream-6.json).

## What each path builds

All paths used `-O2` and the same frozen standard library (`aeb051c4d6aace8fea3663910425b069433c6cba`). We disabled the `goosew` daemon, and each timed build started a fresh process.

- **Compiler under test** (`5741dc4c2ed1b3a9a9e39c50dc70d9411ca291ecdc689aafe5a1d51ca7884b3e`): extracted from the published `goose-to-wasm-v2026.6-17-linux-x64.tar.gz` archive (`5ff59885b4a51bc4c030bde315c09fdbf9fb6916187d17fc3ad48712ba6bc833`), built by the release workflow from Snapshot 106 seed `262bbd6cdb157362b23a80ec5eec54424731f957aac270107fee0697507b4a67` on Ubuntu 24.04 using Clang 23.1.8 (`fixed_point: true`, `profile_used: true`; see [build-info.json](build-info.json)).
- **Direct Wasm (`--jobs auto`)** compiled with the default portable pooled multi-memory layout to a byte-identical Wasm64 module (`c58b3e8d74d113a19e0642390aed8bfe1f5d48bea61deb18afad7afe17dec30d`, 8,600,854 bytes — 14.0% smaller than `v2026.6-12`'s 10,005,955 bytes) while also checking and emitting 1,204 redundant-cast warnings on the frozen `aeb051c4` sources (`stderr` redirected to `/dev/null`).
- **`goosew` + `wtime-aot v0.18.34`** compiled through the default sparse Wasm64 AOT stack layout with an explicit `--wasm-stack-reserve 256M` override (above the 64 MiB default per-stack stride, required for the 82k-LOC compiler self-rebuild) using the standalone `wtime-aot` executable (`3926b79f7d7cc98f082c8684b628b18b8c5a39f12f720b1b0d75bdc2d083098e`, extracted from official `wtime-aot-v0.18.34-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `c1f11a4aa1ed3efba007439fbffdb5099d98836cacf81f07bea843c729b09bd2`): `707db8fc2ae908a4d89a1320541881e837fa6a9affb5c3f1e11f755c1e383104` (14,071,789 bytes) on Intel AVX-512 guests (`Xeon 8573C` and `Xeon 8370C`) and `ead9f95571ac50ac1466fe54f68da9886ea34a1c7d58a68f68cf0e5e98abd945` (14,071,789 bytes) on AMD AVX2 guests (`EPYC 7763`) — 13.5% smaller and 12–25% faster relative to upstream than `v2026.6-16` (`16.26 MB`, 242–290×), and 26.4% smaller than `v2026.6-12`'s 19,119,352 bytes. After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **Direct Wasm (`--jobs 1`)** ran 12 additional quiet single-core builds on each guest (`single_core_trials`), producing the same byte-identical Wasm64 module (`c58b3e8d...`).
- **`goosew` + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects were compiled fresh, and timing stopped after linking.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8 via the [reference script](../../2026-12-17/compiler-pages/reference.py), priming the runtime on the same small example. Both Clang paths verified the identical Clang 23.1.8 binary on each guest (`clang_sha256`).

We checked background load for 350 ms before starting each pair, single-core trial, or native build. A timed build could average at most 0.5 other busy logical CPUs (`other_cpus` stayed within `0.02–0.04` on the upstream builds and `<= 0.22` across all paired, single-core, and Clang trials). All 72 paired builds, 72 single-core builds, 18 Clang builds, and 6 upstream builds passed the quiet threshold without rejection.

We ran one copy of each byte-identical Wasm and `wtime-aot` output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. Every path on all six runners reproduced the frozen reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`.

## Reproduce

Use the [workflow](hosted.yml) and [measurement script](measure.py) for the exact release archive checksums, toolchain pins, and hash checks. Run `python3 bench/readme_charts.py --check` to verify [self_build_release.svg](../../../charts/self_build_release.svg) against these JSON files.
