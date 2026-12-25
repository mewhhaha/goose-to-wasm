# Snapshot 114 (`v2026.6-25`)

This release targets Goose `v2026.6`. It makes `-O2` Wasm about 10% smaller and closes gaps in the bounds checks of loops at `-O2`.

## Changes since `v2026.6-24`

- **Bounds checks in loops (#84).** A loop that replaced a value it also reached through a reference could read or write out of bounds, or use a stale value, at `-O2`.
- **Smaller Wasm (#85).** A pass over each finished function body removes needless locals. [What changed and what it costs](../tidy-wasm/README.md)
- **Threads.** Emission gets a thread for every job. In large programs one used to wait at the end.

## Bootstrap

Start from [Snapshot 113](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-24/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64.

```sh
r=$PWD/build/release114
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 4 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata-23 --preview-build "$r/preview" --output "$r/training"
cp "$r/training/bootstrap/"* bootstrap/
python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir "$r/default"
```

Clang came from conda-forge (`clang`, `compiler-rt` and `llvm-tools` 23.1.0). A `clang-23` wrapper passed `--no-default-config --target=x86_64-pc-linux-gnu --gcc-toolchain=/usr`, because the profile names that target.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `c0e99dcd5ec7d07a76c498badd8ae7ac06332dc02a41c9dfc0a6287b7a4caa84`. The profile's SHA-256 is `04bda5e24e3e4e7a188cfbb130631c0df68d7f99aa4e4fbe999c6913d2f02f5f`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `4b60613490c5c81bd65f7a47f35c4a67cd546c6bd53fea753ee7e3bbe535045f`).

## Comparison with the published `v2026.6-24` Linux build

Same four-core cloud machine, `-O2`, medians of 40 alternating runs. Times include process start. [Raw data](examples.json)

| Example | Wasm bytes | Compile ms |
|---|---|---|
| `errors` | 16,779 → 15,065 | 10.0 → 9.3 |
| `functions` | 29,990 → 27,107 | 14.1 → 13.3 |
| `life` | 9,752 → 8,914 | 7.1 → 6.9 |
| `maze` | 11,119 → 10,190 | 8.4 → 7.9 |
| `sieve` | 5,552 → 5,096 | 7.0 → 6.5 |
| `sorting` | 29,127 → 26,371 | 11.5 → 12.0 |
| `squares` | 621 → 589 | 4.6 → 3.9 |
| `sudoku` | 5,593 → 5,245 | 7.7 → 6.8 |
| `tour` | 17,794 → 15,995 | 7.1 → 7.0 |
| `vm` | 12,998 → 11,385 | 6.7 → 6.5 |

The total falls from 139,325 to 125,957 bytes, 9.6% less.

**Very large programs take longer to compile.** `goosew` compiling itself to Wasm64, milliseconds, median of 9 to 21 alternating runs:

| Jobs | `v2026.6-24` | `v2026.6-25` |
|---|---:|---:|
| 1 | 1,084 | 1,242 |
| 2 | 791 | 761 |
| 3 | 632 | 690 |
| 4 (default here) | 528 | 562 |
| 8, on four cores | 552 | 636 |

## Drawing and encoding a picture

The [program from Snapshot 112](../../2026-12-24/snapshot-112/draw_scene_bench.goose), microseconds per frame. `wtime-aot` v0.18.51 is the published build. V0.18.52 was built from its sources, because its release was still waiting for GitHub's machines.

| `goosew` | `wtime-aot` | Draw | Encode | Draw, Wasm64 | Encode, Wasm64 |
|---|---|---:|---:|---:|---:|
| `v2026.6-24` | v0.18.51 | 318 | 794 | 326 | 667 |
| `v2026.6-25` | v0.18.51 | 324 | 808 | 319 | **916** |
| `v2026.6-24` | v0.18.52 | 320 | 803 | 322 | 660 |
| `v2026.6-25` | v0.18.52 | 328 | 828 | 321 | 658 |

The first two columns use `--target wasm-direct --wasm-max-pages 2048 -O2`, medians of 20 alternating runs ([raw data](draw-scene.json)). The last two use `--wasm-memory64 --wasm-sparse-stacks --wasm-max-pages 65536 --wasm-bundled-host -O2`, medians of 9 ([raw data](draw-scene-wasm64.json)). The Wasm32 program shrinks from 72,079 to 65,612 bytes.

**Wasm64 programs need `wtime-aot` v0.18.52.** With v0.18.51, encoding takes 1.4 times as long as before. The other differences are within noise.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime and `wtime-aot` built from the v0.18.52 sources.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Conformance, native in three units | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 398 run, 11 skipped, none failed |
| Backend tests | 151 run, 6 skipped, none failed |
| Output compared with `v2026.6-24` | 10,885 builds, 1,414 differ, all with the same exit status and messages |

The backend run skipped `tests/test_linux_host.py`, `tests/test_portable_host.py` and `tests/test_wasm_jobs.py` for lack of tools on the path. They pass with this release's `goosew`, WABT and the published `wtime-aot` v0.18.51.

`tests/tidy_fuzz.py` found no differences in 7,800 random modules.
