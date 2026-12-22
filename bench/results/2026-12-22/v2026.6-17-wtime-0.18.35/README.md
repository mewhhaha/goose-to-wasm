# Compiling goosew with four toolchains (`v2026.6-17` + `wtime-aot v0.18.35`)

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with the published, verified Clang-23 PGO Linux x64 release of [`goosew v2026.6-17`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-17) (Snapshot 106), official [`wtime-aot v0.18.35`](https://github.com/mewhhaha/wtime/releases/tag/v0.18.35) (Goose Edition), and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times (six GitHub Actions runners)

The hero chart compares the fastest Intel and AMD runners from this run (`Xeon 6973P-C` on runner 1 and `EPYC 9V45` on runner 3); all six runners from the same [workflow run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51157327261) are recorded below.

| Build path | Xeon 6973P-C (R1) | EPYC 9V45 (R3) | EPYC 9V74 (R2) | Xeon 8573C (R5) | EPYC 7763 (R6) | EPYC 7763 (R4) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 298.4 ms (**1,140×**) | 235.1 ms (**1,167×**) | 260.8 ms (**1,449×**) | 355.3 ms (**1,224×**) | 310.4 ms (**1,640×**) | 324.2 ms (**1,582×**) |
| Direct Wasm64 (`--jobs 1`) | 472.7 ms (**720×**) | 370.8 ms (**740×**) | 411.8 ms (**918×**) | 560.1 ms (**776×**) | 486.1 ms (**1,047×**) | 504.4 ms (**1,017×**) |
| `goosew` + `wtime-aot v0.18.35` | 733.2 ms (**464×**) | 629.0 ms (**436×**) | 803.1 ms (**471×**) | 1.03 s (**421×**) | 1.09 s (**465×**) | 1.11 s (**462×**) |
| `goosew` + Clang | 30.24 s (**11.3×**) | 26.25 s (**10.5×**) | 35.28 s (**10.7×**) | 41.83 s (**10.4×**) | 52.57 s (**9.7×**) | 53.32 s (**9.6×**) |
| Upstream Goose + Clang | 340.30 s (1×) | 274.38 s (1×) | 377.90 s (1×) | 434.89 s (1×) | 508.95 s (1×) | 512.74 s (1×) |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. All six Ubuntu 24.04 guests had four vCPUs. Measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an Intel Xeon 6973P-C. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an AMD EPYC 9V74. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).
- Runner 3 used an AMD EPYC 9V45. See the [goosew samples](goosew-3.json) and [upstream reference](upstream-3.json).
- Runner 4 used an AMD EPYC 7763. See the [goosew samples](goosew-4.json) and [upstream reference](upstream-4.json).
- Runner 5 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-5.json) and [upstream reference](upstream-5.json).
- Runner 6 used an AMD EPYC 7763. See the [goosew samples](goosew-6.json) and [upstream reference](upstream-6.json).

## What each path builds

All paths used `-O2` and the same frozen standard library (`aeb051c4d6aace8fea3663910425b069433c6cba`). We disabled the `goosew` daemon, and each timed build started a fresh process.

- **Compiler under test** (`5741dc4c2ed1b3a9a9e39c50dc70d9411ca291ecdc689aafe5a1d51ca7884b3e`): extracted from the published `goose-to-wasm-v2026.6-17-linux-x64.tar.gz` archive (`5ff59885b4a51bc4c030bde315c09fdbf9fb6916187d17fc3ad48712ba6bc833`), built by the release workflow from Snapshot 106 seed `262bbd6cdb157362b23a80ec5eec54424731f957aac270107fee0697507b4a67` on Ubuntu 24.04 using Clang 23.1.8 (`fixed_point: true`, `profile_used: true`; see [build-info.json](build-info.json)).
- **Direct Wasm (`--jobs auto`)** compiled with the default portable pooled multi-memory layout to a byte-identical Wasm64 module (`c58b3e8d74d113a19e0642390aed8bfe1f5d48bea61deb18afad7afe17dec30d`, 8,600,854 bytes) while also checking and emitting 1,204 redundant-cast warnings on the frozen `aeb051c4` sources (`stderr` redirected to `/dev/null`).
- **`goosew` + `wtime-aot v0.18.35`** compiled through the default sparse Wasm64 AOT stack layout with an explicit `--wasm-stack-reserve 256M` override (above the 64 MiB default per-stack stride, required for the 82k-LOC compiler self-rebuild) using the standalone `wtime-aot` executable (`bad98984bf1e71dae858a3adf0e7e2fbec7418d91c4f6e2f8e62c24871cad99e`, extracted from official `wtime-aot-v0.18.35-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `32de7307f445377e067dcb199627be522c58c03f31776d405845effef2eabd8b`): `bbdb58552a560185f061ca7c377558dbfa82af9e990d0627096bbe3695a4f577` (14,071,789 bytes) on AVX-512 guests (`Xeon 6973P-C`, `EPYC 9V45`, `EPYC 9V74`, and `Xeon 8573C`) and `042b7c0457df53743da21a28936886c7bf233e81dea4ef46d715f649e647615c` (14,071,789 bytes) on AVX2 guests (`EPYC 7763`). Relative to [`wtime-aot v0.18.34`](../v2026.6-17/README.md) on the same `goosew v2026.6-17` binary, native AOT self-build speedup jumped from `306×` to **`421×`** on `Xeon 8573C` (`1.41 s` → `1.03 s`) and from `326–327×` to **`462–465×`** on `EPYC 7763` (`1.54–1.57 s` → `1.09–1.11 s`), reaching **`629.0 ms`** (**`436×`**) on `EPYC 9V45`, **`733.2 ms`** (**`464×`**) on `Xeon 6973P-C`, and **`803.1 ms`** (**`471×`**) on `EPYC 9V74`. After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **Direct Wasm (`--jobs 1`)** ran 12 additional quiet single-core builds on each guest (`single_core_trials`), producing the same byte-identical Wasm64 module (`c58b3e8d...`).
- **`goosew` + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects were compiled fresh, and timing stopped after linking.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8 via the [reference script](../../2026-12-17/compiler-pages/reference.py), priming the runtime on the same small example. Both Clang paths verified the identical Clang 23.1.8 binary on each guest (`clang_sha256`).

We checked background load for 350 ms before starting each pair, single-core trial, or native build. A timed build could average at most 0.5 other busy logical CPUs (`other_cpus` stayed within `0.02–0.04` on the upstream builds and `<= 0.26` across all paired, single-core, and Clang trials). All 72 paired builds, 72 single-core builds, 18 Clang builds, and 6 upstream builds passed the quiet threshold without rejection.

We ran one copy of each byte-identical Wasm and `wtime-aot` output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. Every path on all six runners reproduced the frozen reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`.

## Reproduce

Use the [workflow](hosted.yml) and [measurement script](measure.py) for the exact release archive checksums, toolchain pins, and hash checks. Run `python3 bench/readme_charts.py --check` to verify [self_build_release.svg](../../../charts/self_build_release.svg) against these JSON files.
