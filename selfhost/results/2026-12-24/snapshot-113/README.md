# Snapshot 113 (`v2026.6-24`)

This release targets Goose `v2026.6`. It makes `-O2` Wasm about 10% smaller and restores bounds checks that `-O2` could drop.

## Changes since `v2026.6-23`

- **Bounds checks (#76).** The bounds pass kept what it knew through a reference after the value was replaced, so an `-O2` program could read out of bounds on every target.
- **Smaller Wasm (#81, #82).** Inlined calls leave fewer copies, blocks and branches. [What changed and what it costs](../smaller-wasm/README.md)
- **Match tables (#79).** A match over five or more integer or enum constants jumps to its arm.
- **`--wasm-word-views` (#77)** shows values of many types in one global `u32` array.
- **Cleanup (#78, #80).** Unused code is gone, and the parallel Wasm compiler passes every option on.

## Bootstrap

Start from [Snapshot 112](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-23/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64.

```sh
r=$PWD/build/release113
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 4 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata-23 --preview-build "$r/preview" --output "$r/training"
cp "$r/training/bootstrap/"* bootstrap/
python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir "$r/default"
```

The compiler came from the official LLVM 23.1.0 archive. A `clang-23` wrapper passed `--target=x86_64-pc-linux-gnu`, the target that the profile names.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `e12739e4bdd1248ccad2da6e6e59a897ff669d22c6dbd1672ca5244a9a5d4b2d`. The profile's SHA-256 is `6d8a5aa532fa6e223008389a9ad6e9f7f7a3c87dc9562be2f1c6379967d848ef`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `f01980b65efc691e1f7871c9f59e0f5469d198903ecc31f1a0696889e5f95101`).

## Comparison with the published `v2026.6-23` Linux build

Same four-core cloud machine, `-O2`, medians of 15 alternating runs. Times include process start. [Raw data](examples.json)

| Example | Wasm bytes | Compile ms |
|---|---|---|
| `errors` | 17,372 → 16,779 | 9.6 → 9.5 |
| `functions` | 34,672 → 29,990 | 13.8 → 14.9 |
| `life` | 10,616 → 9,752 | 7.9 → 7.1 |
| `maze` | 12,178 → 11,119 | 8.6 → 8.4 |
| `sieve` | 5,753 → 5,552 | 7.3 → 7.0 |
| `sorting` | 33,841 → 29,127 | 12.2 → 12.3 |
| `squares` | 637 → 621 | 4.3 → 4.3 |
| `sudoku` | 6,030 → 5,593 | 7.6 → 7.3 |
| `tour` | 18,497 → 17,794 | 8.3 → 8.4 |
| `vm` | 13,563 → 12,998 | 8.5 → 8.1 |

Compile times are the same within noise. With the drawing and H.264 program (81,992 → 72,124 bytes) the total falls from 235,151 to 211,449 bytes, 10.1% less.

## Drawing and encoding a picture

The [program from Snapshot 112](../snapshot-112/draw_scene_bench.goose), built the same way. Times per frame are the median of 20 alternating runs with the published Linux builds of `wtime-aot`. [Raw data](draw-scene.json), in the order draw, encode

| `goosew` | `wtime-aot` | Draw | Encode |
|---|---|---|---|
| `v2026.6-23` | v0.18.47 | 488 µs | 1,070 µs |
| `v2026.6-24` | v0.18.47 | 609 µs | 1,110 µs |
| `v2026.6-23` | v0.18.48 | 528 µs | 1,110 µs |
| `v2026.6-24` | v0.18.48 | 641 µs | 1,099 µs |

**Drawing is about 20 to 25% slower with this release.** `wtime-aot` keeps one more of the loop's values in memory, although the loop has fewer Wasm instructions. V8 runs the same loop about 10% faster than before. Encoding is the same within noise.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime and the published `wtime-aot` v0.18.48.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Conformance, native in three units | 6,988 / 6,988 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 398 run, 12 skipped, none failed |
| Backend tests | 148 run, 1 skipped, none failed |
| Output compared with `v2026.6-23` | 10,885 builds, 1,505 differ, all with the same exit status and messages |

The size work first ran an outer `defer` twice when an inlined body returned from a nested block, which none of these stages noticed. The cases are now in `tests/test_inlined_bodies.py`. This release's `goosew` also compiled 1,600 random programs with nested blocks, defers and early returns, some behind constant conditions, and they printed the same at `-O0` and `-O2`.

`tests/test_linux_host.py` and `tests/test_portable_host.py` pass on x64 with this release's `goosew` and wtime v0.18.48.
