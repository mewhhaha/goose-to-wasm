# Compiling goosew with four toolchains (`v2026.6-18` + `wtime-aot v0.18.38`)

We built [the same large Goose project](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba/selfhost) with the published, verified Clang-23 PGO Linux x64 release of [`goosew v2026.6-18`](https://github.com/mewhhaha/goose-to-wasm/releases/tag/v2026.6-18) (Snapshot 107), official [`wtime-aot v0.18.38`](https://github.com/mewhhaha/wtime/releases/tag/v0.18.38) (Goose Edition, adding bit-exact x64 AOT compilation speedups over `v0.18.36`), and [upstream Goose v2026.6](https://github.com/aardappel/goose/releases/tag/v2026.6). The entry point `selfhost/main.goose` and its compiler imports total 82,100 lines across 27 files, excluding the standard library. The source revision stays fixed across releases.

## Build times (six GitHub Actions runners)

The hero chart compares the fastest Intel and AMD runners from this run (`Xeon 6975P-C` on runner 1 and `EPYC 9V45` on runner 6); all six runners from the same [workflow run](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51324103529) are recorded below.

| Build path | Xeon 6975P-C (R1) | EPYC 9V45 (R6) | EPYC 9V74 (R5) | Xeon 8573C (R3) | Xeon 8573C (R4) | EPYC 7763 (R2) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Wasm64 (`--jobs auto`) | 303.1 ms (**1,170×**) | 238.7 ms (**1,088×**) | 260.8 ms (**1,453×**) | 333.8 ms (**1,302×**) | 363.1 ms (**1,214×**) | 311.1 ms (**1,703×**) |
| Direct Wasm64 (`--jobs 1`) | 490.3 ms (**723×**) | 378.4 ms (**686×**) | 416.2 ms (**911×**) | 498.3 ms (**872×**) | 569.9 ms (**773×**) | 485.1 ms (**1,092×**) |
| `goosew` + `wtime-aot v0.18.38` | 681.8 ms (**520×**) | 554.0 ms (**469×**) | 707.6 ms (**536×**) | 888.7 ms (**489×**) | 921.9 ms (**478×**) | 960.3 ms (**552×**) |
| `goosew` + Clang | 31.11 s (**11.4×**) | 26.57 s (**9.8×**) | 35.26 s (**10.7×**) | 40.85 s (**10.6×**) | 42.41 s (**10.4×**) | 53.05 s (**10.0×**) |
| Upstream Goose + Clang | 354.64 s (1×) | 259.66 s (1×) | 378.97 s (1×) | 434.57 s (1×) | 440.78 s (1×) | 529.70 s (1×) |

![Self-build time by compiler and runner](../../../charts/self_build_release.svg)

Each speedup divides one upstream build by the median time for that path on the same runner. All six Ubuntu 24.04 guests had four vCPUs. Measurements cover compilation through the final output file, including native linking where applicable. Execution and correctness checks took place outside the timed interval.

- Runner 1 used an Intel Xeon 6975P-C. See the [goosew samples](goosew-1.json) and [upstream reference](upstream-1.json).
- Runner 2 used an AMD EPYC 7763. See the [goosew samples](goosew-2.json) and [upstream reference](upstream-2.json).
- Runner 3 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-3.json) and [upstream reference](upstream-3.json).
- Runner 4 used an Intel Xeon Platinum 8573C. See the [goosew samples](goosew-4.json) and [upstream reference](upstream-4.json).
- Runner 5 used an AMD EPYC 9V74. See the [goosew samples](goosew-5.json) and [upstream reference](upstream-5.json).
- Runner 6 used an AMD EPYC 9V45. See the [goosew samples](goosew-6.json) and [upstream reference](upstream-6.json).

## What each path builds

All paths used `-O2` and the same frozen standard library (`aeb051c4d6aace8fea3663910425b069433c6cba`). We disabled the `goosew` daemon, and each timed build started a fresh process.

- **Compiler under test** (`eaddd335cafe437d2b65a3005615e12570b74e1d86ad426f074b3ecc277bdd0e`): extracted from the published `goose-to-wasm-v2026.6-18-linux-x64.tar.gz` archive (`39083d4f19847448574878d76729a34098663450b2c7aaeeaa92371bdce6963c`), built by the release workflow from Snapshot 107 seed `bfcdfac4c9e2ceb88903012f492a5391077677416c7073d3bc5058beb60588fd` on Ubuntu 24.04 using Clang 23.1.8 (`fixed_point: true`, `profile_used: true`; see [build-info.json](build-info.json)).
- **Direct Wasm (`--jobs auto`)** compiled with the default portable pooled multi-memory layout to a byte-identical Wasm64 module (`c58b3e8d74d113a19e0642390aed8bfe1f5d48bea61deb18afad7afe17dec30d`, 8,600,854 bytes) while also checking and emitting 1,204 redundant-cast warnings on the frozen `aeb051c4` sources (`stderr` redirected to `/dev/null`).
- **`goosew` + `wtime-aot v0.18.38`** compiled through the default sparse Wasm64 AOT stack layout with an explicit `--wasm-stack-reserve 256M` override (above the 64 MiB default per-stack stride, required for the 82k-LOC compiler self-rebuild) using the standalone `wtime-aot` executable (`eb9f9f214d65ffdba93bce9c93874bb839f0d9a0de0b5d96726b3613e408ea84`, extracted from official `wtime-aot-v0.18.38-x86_64-unknown-linux-gnu.tar.gz`, SHA-256 `fff5f7e769ff9cf56e53efbfe3b28b44e0e87b168450b246dee039988a5d3c2c`): `edd9bb6859f5241407c5ce7367267279a9a098c7d2e9ac33670239266a1e782b` (14,063,597 bytes) on AVX-512 guests (`Xeon 6975P-C`, `EPYC 9V45`, `EPYC 9V74`, and `Xeon 8573C`) and `49e77e312bc55c7f4378b28bbec20ff93bead3feee0dd75e21f11278219a62f8` (14,063,597 bytes) on the AVX2 guest (`EPYC 7763`). Relative to [`v2026.6-18` + `wtime-aot v0.18.36`](../v2026.6-18-wtime-0.18.36/README.md), every guest built the native Linux x64 executable in under one second, cutting end-to-end AOT wall time by `51–141 ms` (`-6.9%` to `-13.7%`) across every CPU family: **`554.0 ms`** (`469×`, down from `627.9 ms`) on `EPYC 9V45`, **`681.8 ms`** (`520×`, down from `732.4–732.9 ms`) on `Xeon 6975P-C`, **`707.6 ms`** (`536×`, down from `781.0 ms`) on `EPYC 9V74`, **`888.7–921.9 ms`** (`478–489×`, down from `1.03 s`) on `Xeon 8573C`, and **`960.3 ms`** (`552×`, down from `1.07 s`) on `EPYC 7763`. After warming up each path once, we alternated which path ran first across 12 accepted pairs.
- **Direct Wasm (`--jobs 1`)** ran 12 additional quiet single-core builds on each guest (`single_core_trials`), producing the same byte-identical Wasm64 module (`c58b3e8d...`).
- **`goosew` + Clang** generated C and compiled the program units in parallel, then linked a Linux x64 executable. Each of three [measured builds](../../2026-12-16/native-c/selfbuild.py) reused the runtime object after compiling a small example. All application objects were compiled fresh, and timing stopped after linking.
- **Upstream Goose** built a Linux x64 executable with Clang 23.1.8 via the [reference script](../../2026-12-17/compiler-pages/reference.py), priming the runtime on the same small example. Both Clang paths verified the identical Clang 23.1.8 binary on each guest (`clang_sha256`).

We checked background load for 350 ms before starting each pair, single-core trial, or native build. A timed build could average at most 0.5 other busy logical CPUs (`other_cpus` stayed within `0.02–0.04` on the upstream builds and `<= 0.31` across all paired, single-core, and Clang trials). All 72 paired builds, 72 single-core builds, 18 Clang builds, and 6 upstream builds passed the quiet threshold without rejection.

We ran one copy of each byte-identical Wasm and `wtime-aot` output, and every native compiler built with Clang, to compile the frozen sources again with one job. Wasmtime 50.0.1 ran the direct module. Every path on all six runners reproduced the frozen reference Wasm SHA-256 `27b5d24d883cbb85204b92e5783419afe22956e4d448178787d3fc9531a7777c`.

## Reproduce

Use the [workflow](hosted.yml) and [measurement script](measure.py) for the exact release archive checksums, toolchain pins, and hash checks. Run `python3 bench/readme_charts.py --check` to verify [self_build_release.svg](../../../charts/self_build_release.svg) against these JSON files.
